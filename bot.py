import asyncio
import json
import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

import discord
from discord.ext import commands

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional dependency
    load_dotenv = None


JOIN_MESSAGE_REGEX = re.compile(
    r"\[(?P<name>[^\]]+)\]\(<?https://steamcommunity\.com/profiles/(?P<steam_id>\d+)>?\)\s+joined the server!\s+\*\*(?P<count>\d+)/60\*\*",
    re.IGNORECASE,
)

STEAM_FILE_PATH = Path(__file__).with_name("steam_discord.json")


class ConfigError(Exception):
    """Raised when the configuration is invalid or incomplete."""


class BattleNetError(Exception):
    """Raised when BattleNET command execution fails."""


@dataclass
class Settings:
    discord_token: str
    guild_id: int
    vpp_channel_id: int
    voice_log_channel_id: int
    voice_channel_ids: Tuple[int, ...]
    whitelist_steam_ids: Tuple[str, ...]
    battle_net_host: str
    battle_net_port: int
    battle_net_password: str
    battle_net_client_path: Path
    steam_discord_path: Path = STEAM_FILE_PATH

    @classmethod
    def from_env(cls) -> "Settings":
        if load_dotenv:
            load_dotenv()

        def require_env(key: str) -> str:
            value = os.getenv(key)
            if not value:
                raise ConfigError(f"Missing required environment variable: {key}")
            return value

        discord_token = require_env("DISCORD_TOKEN")
        guild_id = int(require_env("GUILD_ID"))
        vpp_channel_id = int(os.getenv("VPP_CHANNEL_ID", "1439942817798426654"))
        voice_log_channel_id = int(os.getenv("VOICE_LOG_CHANNEL_ID", "1420468072934019242"))

        voice_ids_raw = os.getenv(
            "VOICE_CHANNEL_IDS",
            "1417423806716182619,1417243508930248895,1417243596796727386",
        )
        voice_channel_ids = tuple(int(item.strip()) for item in voice_ids_raw.split(",") if item.strip())

        whitelist_ids_raw = os.getenv(
            "WHITELIST_STEAM_IDS",
            "76561198207165013,76561198317293678",
        )
        whitelist_steam_ids = tuple(item.strip() for item in whitelist_ids_raw.split(",") if item.strip())

        battle_net_host = require_env("BATTLE_NET_HOST")
        battle_net_port = int(require_env("BATTLE_NET_PORT"))
        battle_net_password = require_env("BATTLE_NET_PASSWORD")
        client_path_raw = require_env("BATTLE_NET_CLIENT_PATH")
        battle_net_client_path = Path(client_path_raw).expanduser().resolve()

        if not battle_net_client_path.exists():
            raise ConfigError(f"BattleNET client not found at {battle_net_client_path}")

        steam_file = Path(os.getenv("STEAM_DISCORD_PATH", STEAM_FILE_PATH))
        if not steam_file.exists():
            raise ConfigError(f"'steam_discord.json' not found at {steam_file}")

        return cls(
            discord_token=discord_token,
            guild_id=guild_id,
            vpp_channel_id=vpp_channel_id,
            voice_log_channel_id=voice_log_channel_id,
            voice_channel_ids=voice_channel_ids,
            whitelist_steam_ids=whitelist_steam_ids,
            battle_net_host=battle_net_host,
            battle_net_port=battle_net_port,
            battle_net_password=battle_net_password,
            battle_net_client_path=battle_net_client_path,
            steam_discord_path=steam_file,
        )


class SteamDiscordMapping:
    def __init__(self, json_path: Path):
        self._json_path = json_path

    def refresh(self) -> Dict[str, Dict[str, str]]:
        try:
            with self._json_path.open("r", encoding="utf-8") as fp:
                raw_data = json.load(fp)
        except FileNotFoundError:
            logging.error("steam_discord.json not found at %s", self._json_path)
            return {}
        except json.JSONDecodeError as exc:
            logging.error("Failed to parse %s: %s", self._json_path, exc)
            return {}

        mapping: Dict[str, Dict[str, str]] = {}
        for nickname, info in raw_data.items():
            steam_id = str(info.get("steamId", "")).strip()
            discord_id = str(info.get("discordId", "")).strip()

            if not steam_id or not discord_id:
                continue

            mapping[steam_id] = {"nickname": nickname, "discord_id": discord_id}
        return mapping

    def get_entry(self, steam_id: str) -> Optional[Dict[str, str]]:
        return self.refresh().get(steam_id)
    
    def get_entry_by_discord_id(self, discord_id: str) -> Optional[Dict[str, str]]:
        """Trouve une entrée par Discord ID et retourne le SteamID et le nickname."""
        mapping = self.refresh()
        for steam_id, data in mapping.items():
            if data.get("discord_id") == str(discord_id):
                return {"steam_id": steam_id, "nickname": data.get("nickname", "Unknown")}
        return None


class BattleNetClient:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._lock = asyncio.Lock()

    async def run_command(self, command: str, timeout: float = 30.0) -> str:
        args = [
            str(self._settings.battle_net_client_path),
            "-host",
            self._settings.battle_net_host,
            "-port",
            str(self._settings.battle_net_port),
            "-password",
            self._settings.battle_net_password,
            "-command",
            command,
        ]

        async with self._lock:
            logging.debug("Running BattleNET command: %s", command)
            process = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
            except asyncio.TimeoutError as exc:
                process.kill()
                raise BattleNetError(f"BattleNET command '{command}' timed out") from exc

        if process.returncode != 0:
            stderr_text = stderr.decode("utf-8", errors="replace")
            raise BattleNetError(f"BattleNET command '{command}' failed: {stderr_text.strip()}")

        output = stdout.decode("utf-8", errors="replace")
        logging.debug("BattleNET output for '%s':\n%s", command, output)
        return output

    async def find_player_slot(
        self,
        player_name: str,
        steam_id: Optional[str],
        retries: int = 3,
        delay: float = 3.0,
    ) -> Optional[int]:
        for attempt in range(1, retries + 1):
            output = await self.run_command("players")
            slot = self._parse_players_output(output, player_name, steam_id)
            if slot is not None:
                return slot

            logging.warning(
                "Unable to locate player '%s' (steam %s) in players list (attempt %s/%s)",
                player_name,
                steam_id,
                attempt,
                retries,
            )
            if attempt < retries:
                await asyncio.sleep(delay)
        return None

    async def kick_slot(self, slot: int, reason: str = "tes pas sur le dicord") -> str:
        command = f'kick {slot} {reason}'
        return await self.run_command(command)

    @staticmethod
    def _parse_players_output(output: str, player_name: str, steam_id: Optional[str]) -> Optional[int]:
        player_name_norm = BattleNetClient._normalize(player_name)
        steam_id = steam_id or ""

        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line or line.startswith(("BattleNET", "Connected", "#", "Players")):
                continue

            slot_match = re.match(r"^#?\s*(\d+)\s+(.*)", line)
            if not slot_match:
                continue

            slot = int(slot_match.group(1))
            remainder = slot_match.group(2)
            remainder_norm = BattleNetClient._normalize(remainder)

            if steam_id and steam_id in remainder:
                return slot

            if player_name_norm and player_name_norm in remainder_norm:
                return slot

        return None

    @staticmethod
    def _normalize(value: str) -> str:
        return re.sub(r"\s+", " ", value.lower()).strip()


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        logging.error("Configuration error: %s", exc)
        sys.exit(1)

    intents = discord.Intents.default()
    intents.message_content = True
    intents.members = True
    intents.voice_states = True
    intents.guilds = True

    bot = commands.Bot(command_prefix="!", intents=intents)
    steam_mapping = SteamDiscordMapping(settings.steam_discord_path)
    battlenet_client = BattleNetClient(settings)

    async def fetch_member(discord_id: int) -> Optional[discord.Member]:
        guild = bot.get_guild(settings.guild_id)
        if guild is None:
            try:
                guild = await bot.fetch_guild(settings.guild_id)
            except discord.HTTPException as exc:
                logging.error("Unable to fetch guild %s: %s", settings.guild_id, exc)
                return None

        member = guild.get_member(discord_id)
        if member is not None:
            return member

        try:
            return await guild.fetch_member(discord_id)
        except discord.NotFound:
            logging.info("Discord member %s not found in guild %s", discord_id, settings.guild_id)
            return None
        except discord.HTTPException as exc:
            logging.error("Failed fetching member %s: %s", discord_id, exc)
            return None

    async def enforce_voice_requirement(player_name: str, steam_id: str) -> None:
        logging.info("🔍 Début de la vérification pour %s (SteamID: %s)", player_name, steam_id)
        
        if steam_id in settings.whitelist_steam_ids:
            logging.info("✅ SteamID %s est whitelisté. Aucune action.", steam_id)
            return

        logging.info("🔎 Recherche du SteamID %s dans steam_discord.json...", steam_id)
        entry = steam_mapping.get_entry(steam_id)
        member: Optional[discord.Member] = None
        
        if entry:
            logging.info("✅ SteamID trouvé dans le mapping: %s", entry.get("nickname", "Unknown"))
            try:
                discord_id = int(entry["discord_id"])
                logging.info("📱 Discord ID associé: %s", discord_id)
            except (TypeError, ValueError):
                logging.warning("⚠️ Discord ID invalide dans le mapping")
                discord_id = None

            if discord_id:
                logging.info("👤 Récupération du membre Discord...")
                member = await fetch_member(discord_id)
                if member:
                    logging.info("✅ Membre Discord trouvé: %s", member)
                    if member.voice and member.voice.channel:
                        logging.info("🎤 Membre dans un channel vocal: %s (ID: %s)", member.voice.channel.name, member.voice.channel.id)
                        if member.voice.channel.id in settings.voice_channel_ids:
                            logging.info(
                                "✅ Membre %s (%s) déjà dans un channel vocal autorisé %s. Aucune action.",
                                member,
                                steam_id,
                                member.voice.channel.id,
                            )
                            return
                        else:
                            logging.warning("⚠️ Membre dans un channel vocal NON autorisé: %s", member.voice.channel.id)
                    else:
                        logging.warning("⚠️ Membre Discord trouvé mais pas dans un channel vocal")
                else:
                    logging.warning("⚠️ Membre Discord non trouvé (ID: %s)", discord_id)
        else:
            logging.info("❌ SteamID %s NON trouvé dans steam_discord.json", steam_id)

        logging.info("🎮 Recherche du joueur sur le serveur DayZ...")
        slot = await battlenet_client.find_player_slot(player_name, steam_id)
        if slot is None:
            logging.warning(
                "❌ Impossible de trouver le slot pour le joueur '%s' (%s). Kick annulé.",
                player_name,
                steam_id,
            )
            return

        logging.info("⚡ Slot trouvé: %s. Exécution du kick...", slot)
        try:
            await battlenet_client.kick_slot(slot)
            logging.info("✅ Joueur kické: '%s' (steam: %s, slot: %s)", player_name, steam_id, slot)
        except BattleNetError as exc:
            logging.error("❌ Échec du kick pour '%s' (slot %s): %s", player_name, slot, exc)

    async def kick_player_by_steam_id(steam_id: str, player_name: str = None) -> None:
        """Kick un joueur par son SteamID."""
        if steam_id in settings.whitelist_steam_ids:
            logging.info("✅ SteamID %s est whitelisté. Aucune action.", steam_id)
            return
        
        logging.info("🎮 Recherche du joueur sur le serveur DayZ (SteamID: %s)...", steam_id)
        slot = await battlenet_client.find_player_slot(player_name or "", steam_id)
        if slot is None:
            logging.info("ℹ️ Joueur '%s' (SteamID: %s) non connecté au serveur. Aucune action.", player_name or "Unknown", steam_id)
            return

        logging.info("⚡ Slot trouvé: %s. Exécution du kick...", slot)
        try:
            await battlenet_client.kick_slot(slot, "tes pas sur le dicord")
            logging.info("✅ Joueur kické: '%s' (steam: %s, slot: %s)", player_name or "Unknown", steam_id, slot)
        except BattleNetError as exc:
            logging.error("❌ Échec du kick pour '%s' (slot %s): %s", player_name or "Unknown", slot, exc)

    @bot.event
    async def on_ready():
        logging.info("Logged in as %s (ID: %s)", bot.user, bot.user.id if bot.user else "unknown")
        logging.info(
            "Monitoring channel %s (vpp-server-info) and voice log channel %s",
            settings.vpp_channel_id,
            settings.voice_log_channel_id,
        )
        logging.info("Authorized voice channels: %s", settings.voice_channel_ids)

    @bot.event
    async def on_message(message: discord.Message):
        # Surveiller le channel de logs vocaux pour détecter les déconnexions
        if message.channel.id == settings.voice_log_channel_id:
            logging.info(
                "🔊 Message reçu dans voice-log | Auteur: %s (Bot: %s) | Contenu: %s",
                message.author,
                message.author.bot,
                message.content[:200] if len(message.content) > 200 else message.content
            )
            
            # Chercher les mentions dans le message (Discord mentionne les utilisateurs qui quittent)
            if message.mentions:
                for mentioned_user in message.mentions:
                    discord_id = str(mentioned_user.id)
                    logging.info("👤 Utilisateur mentionné détecté: %s (ID: %s)", mentioned_user, discord_id)
                    
                    # Vérifier si c'est une déconnexion d'un channel vocal autorisé
                    message_lower = message.content.lower()
                    if any(keyword in message_lower for keyword in ["left", "quitté", "quitter", "disconnect", "déconnecté", "parti", "vient de quitter"]):
                        # Vérifier si le message concerne un channel vocal autorisé
                        channel_mentioned = False
                        for voice_channel_id in settings.voice_channel_ids:
                            if str(voice_channel_id) in message.content or f"<#{voice_channel_id}>" in message.content:
                                channel_mentioned = True
                                break
                        
                        if channel_mentioned or any(str(vc_id) in str(message.channel) for vc_id in settings.voice_channel_ids):
                            logging.info("🚨 DÉCONNEXION DÉTECTÉE - Utilisateur %s a quitté un channel vocal autorisé", mentioned_user)
                            
                            # Trouver le SteamID
                            entry = steam_mapping.get_entry_by_discord_id(discord_id)
                            if entry:
                                steam_id = entry["steam_id"]
                                player_name = entry["nickname"]
                                logging.info("✅ SteamID trouvé: %s (Joueur: %s)", steam_id, player_name)
                                await kick_player_by_steam_id(steam_id, player_name)
                            else:
                                logging.warning("⚠️ Discord ID %s non trouvé dans steam_discord.json", discord_id)
            
            # Vérifier aussi dans les embeds
            if message.embeds:
                for embed in message.embeds:
                    embed_text = f"{embed.title or ''} {embed.description or ''}"
                    logging.info("📋 Embed dans voice-log: %s", embed_text[:300])
                    
                    # Chercher des mentions dans les embeds
                    if embed.description:
                        # Extraire les IDs Discord depuis les mentions dans l'embed
                        mention_pattern = r"<@!?(\d+)>"
                        mentions = re.findall(mention_pattern, embed.description)
                        for discord_id in mentions:
                            logging.info("👤 Discord ID trouvé dans embed: %s", discord_id)
                            
                            # Vérifier si c'est une déconnexion
                            embed_lower = embed_text.lower()
                            is_disconnect = any(keyword in embed_lower for keyword in ["left", "quitté", "quitter", "disconnect", "déconnecté", "vient de quitter"])
                            
                            if is_disconnect:
                                # Vérifier si le message concerne un channel vocal autorisé
                                channel_mentioned = False
                                embed_full = embed.description or ""
                                for voice_channel_id in settings.voice_channel_ids:
                                    if str(voice_channel_id) in embed_full or f"<#{voice_channel_id}>" in embed_full:
                                        channel_mentioned = True
                                        logging.info("✅ Channel vocal autorisé détecté: %s", voice_channel_id)
                                        break
                                
                                if channel_mentioned:
                                    logging.info("🔍 Recherche du SteamID pour Discord ID: %s", discord_id)
                                    entry = steam_mapping.get_entry_by_discord_id(discord_id)
                                    if entry:
                                        steam_id = entry["steam_id"]
                                        player_name = entry["nickname"]
                                        logging.info("✅ SteamID trouvé: %s (Joueur: %s)", steam_id, player_name)
                                        logging.info("🚨 DÉCONNEXION DÉTECTÉE DANS EMBED - %s (SteamID: %s)", player_name, steam_id)
                                        await kick_player_by_steam_id(steam_id, player_name)
                                    else:
                                        logging.warning("⚠️ Discord ID %s non trouvé dans steam_discord.json", discord_id)
                                else:
                                    logging.debug("ℹ️ Déconnexion détectée mais pas d'un channel vocal autorisé")
                            else:
                                logging.debug("ℹ️ Message ne contient pas de mot-clé de déconnexion")
            
            await bot.process_commands(message)
            return
        
        # Log tous les messages dans le channel surveillé (même ceux des bots/webhooks)
        if message.channel.id == settings.vpp_channel_id:
            logging.info(
                "📨 Message reçu dans vpp-server-info | Auteur: %s (Bot: %s) | Contenu: %s",
                message.author,
                message.author.bot,
                message.content[:200] if len(message.content) > 200 else message.content
            )
            
            # Vérifier aussi les embeds (les webhooks utilisent souvent des embeds)
            if message.embeds:
                for i, embed in enumerate(message.embeds):
                    embed_text = f"Title: {embed.title} | Description: {embed.description} | Footer: {embed.footer.text if embed.footer else None}"
                    logging.info("📋 Embed #%s détecté: %s", i+1, embed_text[:300])
                    
                    # Chercher le pattern dans les embeds aussi
                    embed_full_text = f"{embed.title or ''} {embed.description or ''} {embed.footer.text if embed.footer else ''}"
                    match_embed = JOIN_MESSAGE_REGEX.search(embed_full_text)
                    if match_embed:
                        player_name = match_embed.group("name").strip()
                        steam_id = match_embed.group("steam_id").strip()
                        logging.info("✅ JOUEUR DÉTECTÉ DANS EMBED - Nom: %s | SteamID: %s", player_name, steam_id)
                        await enforce_voice_requirement(player_name, steam_id)
                        await bot.process_commands(message)
                        return

        if message.channel.id != settings.vpp_channel_id:
            # Ignorer les messages des bots dans les autres channels
            if message.author.bot:
                return
            await bot.process_commands(message)
            return
        
        # Dans le channel surveillé, on traite même les messages des bots (webhooks)

        # Essayer de matcher le pattern dans le contenu du message
        match = JOIN_MESSAGE_REGEX.search(message.content)
        if not match:
            logging.debug("❌ Message ne correspond pas au pattern de connexion")
            await bot.process_commands(message)
            return

        player_name = match.group("name").strip()
        steam_id = match.group("steam_id").strip()
        logging.info("✅ JOUEUR DÉTECTÉ - Nom: %s | SteamID: %s", player_name, steam_id)

        await enforce_voice_requirement(player_name, steam_id)
        await bot.process_commands(message)

    try:
        await bot.start(settings.discord_token)
    except KeyboardInterrupt:
        logging.info("Shutting down...")
    finally:
        await bot.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

