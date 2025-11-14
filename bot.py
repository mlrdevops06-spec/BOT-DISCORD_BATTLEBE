import discord
from discord.ext import commands
import json
import re
import subprocess
import os
import traceback
from dotenv import load_dotenv

# Charger les variables d'environnement depuis .env
load_dotenv()

# === CONFIG BOT DISCORD ===
intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# === CONFIG IDs ===
GUILD_ID = int(os.getenv("GUILD_ID"))
VOICE_CHANNEL_IDS = [int(x.strip()) for x in os.getenv("VOICE_CHANNEL_IDS").split(",")]
WEBHOOK_CHANNEL_ID = int(os.getenv("WEBHOOK_CHANNEL_ID"))
VOICE_LOG_CHANNEL_ID = int(os.getenv("VOICE_LOG_CHANNEL_ID"))

# === WHITELIST STEAMIDS ===
# SteamIDs autorisés à se connecter sans être dans un channel vocal
WHITELIST_STEAM_IDS = [x.strip() for x in os.getenv("WHITELIST_STEAM_IDS").split(",")]

# === BATTLE.NET CONFIG ===
BATTLE_NET_HOST = os.getenv("BATTLE_NET_HOST")
BATTLE_NET_PORT = int(os.getenv("BATTLE_NET_PORT"))
BATTLE_NET_PASSWORD = os.getenv("BATTLE_NET_PASSWORD")
BATTLE_NET_CLIENT_PATH = os.getenv("BATTLE_NET_CLIENT_PATH")

# === CHARGER LE MAPPING STEAMID ↔ DISCORDID ===
with open("steam_discord.json", "r") as f:
    steam_discord_map = json.load(f)

# === EVENTS BOT ===
@bot.event
async def on_ready():
    print(f"✅ Connecté en tant que {bot.user}")
    print(f"🔍 Surveillance active du channel webhook CFCloud: {WEBHOOK_CHANNEL_ID}")
    print(f"📋 Surveillance active du channel de logs vocaux: {VOICE_LOG_CHANNEL_ID}")
    print(f"🎤 Channels vocaux autorisés: {', '.join(map(str, VOICE_CHANNEL_IDS))}")
    print(f"⚙️  Bot prêt à vérifier les connexions de joueurs!")

# === SURVEILLANCE DES DÉCONNEXIONS DISCORD ===
@bot.event
async def on_member_remove(member):
    """Détecte quand un membre quitte le serveur Discord et le kick du jeu"""
    if member.guild.id != GUILD_ID:
        return
    
    print(f"🚪 Membre Discord a quitté le serveur: {member.name} (ID: {member.id})")
    
    # Chercher le joueur dans le mapping par DiscordID
    player_name = None
    for name, player_data in steam_discord_map.items():
        discord_id = None
        if isinstance(player_data, dict):
            discord_id = player_data.get("discordId") or player_data.get("discord")
        elif isinstance(player_data, list) and len(player_data) >= 2:
            discord_id = player_data[1]
        
        if discord_id and str(discord_id) == str(member.id):
            player_name = name
            break
    
    if not player_name:
        print(f"⚠️ Aucun joueur trouvé dans le mapping pour DiscordID: {member.id}")
        return
    
    print(f"👤 Joueur trouvé dans le mapping: {player_name}")
    print(f"🔍 Vérification si le joueur est connecté au serveur de jeu...")
    
    # Vérifier si le joueur est connecté et le kicker
    await kick_player_via_battlenet(player_name, "Vous avez quitté le serveur Discord")

# === SURVEILLANCE DES WEBHOOKS CFCLOUD ===
@bot.event
async def on_message(message):
    # Surveiller le channel de logs vocaux pour détecter les départs
    if message.channel.id == VOICE_LOG_CHANNEL_ID:
        print(f"📋 ========== MESSAGE DÉTECTÉ DANS LE CHANNEL DE LOGS VOCAUX ==========")
        print(f"   Auteur: {message.author.name} (Bot: {message.author.bot})")
        print(f"   Message ID: {message.id}")
        print(f"   Contenu brut: {repr(message.content) if message.content else 'Aucun contenu'}")
        print(f"   Contenu (premiers 200 chars): {message.content[:200] if message.content else 'Aucun contenu'}")
        print(f"   Nombre d'embeds: {len(message.embeds)}")
        print(f"   Mentions: {[m.id for m in message.mentions]}")
        
        # Logger tous les détails des embeds
        for i, embed in enumerate(message.embeds):
            print(f"   --- Embed #{i+1} ---")
            print(f"      Titre: {repr(embed.title) if embed.title else 'Aucun titre'}")
            print(f"      Description: {repr(embed.description) if embed.description else 'Aucune description'}")
            print(f"      Footer: {repr(embed.footer.text) if embed.footer else 'Aucun footer'}")
            print(f"      Author: {repr(embed.author.name) if embed.author else 'Aucun author'}")
            print(f"      Nombre de champs: {len(embed.fields)}")
            for j, field in enumerate(embed.fields):
                print(f"         Champ #{j+1}: {repr(field.name)} = {repr(field.value)}")
        
        print(f"📋 =================================================================")
        await check_voice_channel_leave(message)
    
    # Log pour debug - vérifier tous les messages dans le channel webhook
    if message.channel.id == WEBHOOK_CHANNEL_ID:
        print(f"🔔 Message détecté dans le channel webhook!")
        print(f"   Auteur: {message.author.name} (Bot: {message.author.bot})")
        print(f"   Contenu: {message.content[:100] if message.content else 'Aucun contenu'}")
        print(f"   Embeds: {len(message.embeds)} embed(s)")
        await check_player_from_webhook(message)
    
    # Ignorer les messages des autres bots pour les commandes
    if message.author.bot:
        await bot.process_commands(message)
        return
    
    # Traiter les commandes normalement
    await bot.process_commands(message)

async def check_voice_channel_leave(message):
    """Détecte quand un joueur quitte un channel vocal via les logs Discord"""
    try:
        # Chercher les patterns de déconnexion vocale
        content = (message.content or "").lower()
        
        # Vérifier dans les embeds aussi (c'est là que Discord met les logs)
        embed_text = ""
        embed_description = ""
        embed_title = ""
        for embed in message.embeds:
            if embed.description:
                embed_description = embed.description
                embed_text += embed.description.lower() + " "
            if embed.title:
                embed_title = embed.title
                embed_text += embed.title.lower() + " "
            for field in embed.fields:
                if field.value:
                    embed_text += field.value.lower() + " "
        
        full_text = (content + " " + embed_text).lower()
        
        # Patterns de déconnexion vocale (format français Discord)
        leave_patterns = ["déconnexion", "vient de quitter", "left", "quitté", "disconnected", "déconnecté", "a quitté", "a déconnecté"]
        is_leave = any(pattern in full_text for pattern in leave_patterns)
        
        if not is_leave:
            print(f"⏭️  Message ignoré (pas une déconnexion vocale)")
            print(f"   Titre: {embed_title[:100] if embed_title else 'Aucun'}")
            print(f"   Description: {embed_description[:100] if embed_description else 'Aucune'}")
            return
        
        print(f"🔍 Déconnexion vocale détectée!")
        print(f"   Titre: {embed_title}")
        print(f"   Description: {embed_description}")
        
        # Extraire l'ID Discord depuis les mentions ou embeds
        discord_id = None
        
        # Chercher dans les mentions du message
        if message.mentions:
            discord_id = str(message.mentions[0].id)
            print(f"👤 ID Discord trouvé via mention: {discord_id}")
        else:
            # Chercher dans le contenu avec regex <@ID> ou <@!ID>
            all_text = (message.content or "") + " " + embed_description
            mention_match = re.search(r'<@!?(\d+)>', all_text)
            if mention_match:
                discord_id = mention_match.group(1)
                print(f"👤 ID Discord trouvé via regex dans contenu/embed: {discord_id}")
            else:
                # Chercher dans les embeds (description, footer, author, etc.)
                for embed in message.embeds:
                    # Chercher dans la description (où se trouve généralement "@Mboy vient de quitter...")
                    if embed.description:
                        desc_match = re.search(r'<@!?(\d+)>', embed.description)
                        if desc_match:
                            discord_id = desc_match.group(1)
                            print(f"👤 ID Discord trouvé via embed description: {discord_id}")
                            break
                    
                    # Chercher dans le footer ou author
                    if embed.footer and embed.footer.text:
                        footer_match = re.search(r'<@!?(\d+)>|(\d{17,19})', embed.footer.text)
                        if footer_match:
                            discord_id = footer_match.group(1) or footer_match.group(2)
                            print(f"👤 ID Discord trouvé via embed footer: {discord_id}")
                            break
                    
                    # Chercher dans tous les champs
                    for field in embed.fields:
                        if field.value:
                            field_match = re.search(r'<@!?(\d+)>|(\d{17,19})', field.value)
                            if field_match:
                                discord_id = field_match.group(1) or field_match.group(2)
                                print(f"👤 ID Discord trouvé via embed field: {discord_id}")
                                break
                    if discord_id:
                        break
        
        if not discord_id:
            print(f"⚠️ ID Discord non trouvé dans le message de logs")
            print(f"📄 Contenu: {message.content[:200] if message.content else 'Aucun contenu'}")
            if message.embeds:
                print(f"📄 Embed: {message.embeds[0].description[:200] if message.embeds[0].description else 'Aucune description'}")
            print(f"🔍 DEBUG - Recherche manuelle de patterns:")
            print(f"   Pattern <@...> dans contenu: {re.findall(r'<@!?(\d+)>', message.content or '')}")
            if message.embeds:
                for embed in message.embeds:
                    if embed.description:
                        print(f"   Pattern <@...> dans description: {re.findall(r'<@!?(\d+)>', embed.description)}")
            return
        
        # Chercher le joueur dans le mapping par DiscordID
        player_name = None
        for name, player_data in steam_discord_map.items():
            player_discord_id = None
            if isinstance(player_data, dict):
                player_discord_id = player_data.get("discordId") or player_data.get("discord")
            elif isinstance(player_data, list) and len(player_data) >= 2:
                player_discord_id = player_data[1]
            
            if player_discord_id and str(player_discord_id) == str(discord_id):
                player_name = name
                break
        
        if not player_name:
            print(f"⚠️ Aucun joueur trouvé dans le mapping pour DiscordID: {discord_id}")
            return
        
        print(f"👤 Joueur trouvé dans le mapping: {player_name}")
        print(f"🔍 Vérification si le joueur est connecté au serveur de jeu...")
        
        # Vérifier si le joueur est connecté et le kicker
        await kick_player_via_battlenet(player_name, "Vous avez quitté le channel vocal Discord")
        
    except Exception as e:
        print(f"❌ Erreur lors de la vérification du log vocal: {e}")
        traceback.print_exc()

async def check_player_from_webhook(message):
    """Vérifie si un joueur connecté (via webhook CFCloud) est dans le channel vocal"""
    print(f"🔍 Analyse du message webhook en cours...")
    try:
        # Extraire le nom du joueur depuis le message
        # Format: [Pior](<url>) joined/left
        full_text = message.content or ""
        
        # Vérifier que le message est bien une notification "joined from"
        if "joined from" not in full_text.lower():
            print(f"⏭️  Message ignoré (pas une notification 'joined from'): {full_text[:100]}")
            return
        
        player_name = None
        
        # Extraire le nom entre crochets [Pior]
        name_match = re.search(r'\[([^\]]+)\]', full_text)
        if name_match:
            player_name = name_match.group(1).strip()
        
        if not player_name:
            print(f"⚠️ Nom du joueur non trouvé dans le message webhook")
            print(f"📄 Contenu: {message.content[:200] if message.content else 'Aucun contenu'}")
            return
        
        print(f"👤 Nom du joueur extrait: {player_name}")
        
        # Chercher le joueur dans le mapping par nom
        player_data = steam_discord_map.get(player_name)
        
        if not player_data:
            print(f"⚠️ Joueur {player_name} non trouvé dans steam_discord.json")
            # On ne peut pas kicker sans SteamID, donc on retourne
            return
        
        # Extraire steamId et discordId selon la structure
        if isinstance(player_data, dict):
            steam_id = player_data.get("steamId") or player_data.get("steam")
            discord_id = player_data.get("discordId") or player_data.get("discord")
        elif isinstance(player_data, list) and len(player_data) >= 2:
            # Format: ["steamId", "discordId"]
            steam_id = player_data[0]
            discord_id = player_data[1]
        else:
            print(f"⚠️ Format de données invalide pour {player_name}")
            return
        
        if not steam_id:
            print(f"⚠️ SteamID non trouvé pour {player_name}")
            return
        
        if not discord_id:
            print(f"⚠️ DiscordID non trouvé pour {player_name}")
            # Vérifier si le SteamID est dans la whitelist
            if str(steam_id) in WHITELIST_STEAM_IDS:
                print(f"✅ Joueur {player_name} (SteamID: {steam_id}) est dans la whitelist - autorisé sans DiscordID")
                return
            # Kick car pas de mapping Discord
            await kick_player_via_battlenet(player_name, "Vous devez être présent sur le vocal Discord")
            return
        
        print(f"✅ SteamID trouvé: {steam_id}, DiscordID: {discord_id}")
        
        # Vérifier si le SteamID est dans la whitelist
        if str(steam_id) in WHITELIST_STEAM_IDS:
            print(f"✅ Joueur {player_name} (SteamID: {steam_id}) est dans la whitelist - autorisé sans channel vocal")
            return
        
        # Vérifier si le membre est dans le channel vocal
        guild = bot.get_guild(GUILD_ID)
        if not guild:
            print("❌ Serveur Discord non trouvé")
            return
        
        member = guild.get_member(int(discord_id))
        
        if not member:
            print(f"⚠️ Membre Discord non trouvé: {discord_id} (Joueur: {player_name})")
            # Kick car le membre n'est pas sur le serveur Discord
            await kick_player_via_battlenet(player_name, "Vous devez être présent sur le vocal Discord")
            return
        
        # Vérifier si le membre est dans l'un des channels vocaux autorisés
        is_in_voice = (member.voice and 
                      member.voice.channel and 
                      member.voice.channel.id in VOICE_CHANNEL_IDS)
        
        if not is_in_voice:
            print(f"⛔ Joueur {member.display_name} (SteamID: {steam_id}) n'est pas dans le channel vocal requis")
            # Utiliser player_name (nom du jeu) et non member.display_name (nom Discord)
            await kick_player_via_battlenet(player_name, "Vous devez être présent sur le vocal Discord")
        else:
            print(f"✅ Joueur {member.display_name} (SteamID: {steam_id}) est autorisé (dans le channel vocal)")
            
    except Exception as e:
        print(f"❌ Erreur lors de la vérification du webhook: {e}")
        traceback.print_exc()

async def kick_player_via_battlenet(player_name, reason):
    """Kick un joueur via BattleNET client"""
    if not player_name:
        print(f"❌ Nom du joueur manquant, impossible de kicker")
        return
    
    if not os.path.exists(BATTLE_NET_CLIENT_PATH):
        print(f"❌ BattleNET client non trouvé à: {BATTLE_NET_CLIENT_PATH}")
        return
    
    try:
        # D'abord, obtenir la liste des joueurs pour trouver le numéro du joueur
        print(f"🔍 Récupération de la liste des joueurs...")
        players_cmd = [
            BATTLE_NET_CLIENT_PATH,
            "-host", BATTLE_NET_HOST,
            "-port", str(BATTLE_NET_PORT),
            "-password", BATTLE_NET_PASSWORD,
            "-command", "players"
        ]
        
        players_result = subprocess.run(
            players_cmd,
            capture_output=True,
            text=True,
            timeout=10,
            cwd=os.path.dirname(BATTLE_NET_CLIENT_PATH)
        )
        
        if players_result.returncode != 0:
            print(f"⚠️ Erreur lors de la récupération de la liste des joueurs")
            return
        
        players_output = players_result.stdout
        print(f"📄 Liste des joueurs:\n{players_output[:500]}")
        
        # Parser la sortie pour trouver le numéro du joueur
        # Format: 0   87.121.208.11:56361   47   53cd09f64a080db3fa66913378c8a7af(OK) Pior
        player_number = None
        lines = players_output.split('\n')
        for line in lines:
            # Chercher la ligne qui contient le nom du joueur (peut être suivi de " (Lobby)" ou autres)
            clean_line = line.lower()
            clean_player_name = player_name.strip().lower()
            
            # Chercher le nom du joueur dans la ligne (gère les cas comme "Pior (Lobby)")
            if clean_player_name in clean_line:
                # Extraire le numéro au début de la ligne (avant le premier espace)
                number_match = re.search(r'^(\d+)\s+', line)
                if number_match:
                    player_number = number_match.group(1)
                    print(f"✅ Numéro du joueur trouvé: #{player_number} (nom: {player_name})")
                    break
        
        if not player_number:
            print(f"⚠️ Joueur {player_name} non trouvé dans la liste des joueurs connectés")
            # Ne pas kicker si le joueur n'est pas trouvé dans la liste
            print(f"❌ Impossible de kicker {player_name} : joueur non trouvé dans la liste")
            return
        else:
            # Utiliser la commande kick avec le numéro du joueur
            # Format: kick <player#> "raison"
            kick_command = f'kick {player_number} "{reason}"'
        
        print(f"🚀 Exécution de la commande BattleNET: {kick_command}")
        
        # Lancer BattleNET client avec l'option -command pour kicker
        kick_cmd = [
            BATTLE_NET_CLIENT_PATH,
            "-host", BATTLE_NET_HOST,
            "-port", str(BATTLE_NET_PORT),
            "-password", BATTLE_NET_PASSWORD,
            "-command", kick_command
        ]
        
        # Exécuter la commande (capture la sortie pour debug)
        result = subprocess.run(
            kick_cmd,
            capture_output=True,
            text=True,
            timeout=10,
            cwd=os.path.dirname(BATTLE_NET_CLIENT_PATH)
        )
        
        if result.returncode == 0:
            print(f"✅ Joueur {player_name} kické avec succès")
            if result.stdout:
                print(f"📄 Sortie BattleNET: {result.stdout[:300]}")
        else:
            print(f"⚠️ BattleNET a retourné un code d'erreur: {result.returncode}")
            if result.stderr:
                print(f"❌ Erreur BattleNET: {result.stderr[:200]}")
            if result.stdout:
                print(f"📄 Sortie BattleNET: {result.stdout[:300]}")
                
    except subprocess.TimeoutExpired:
        print(f"❌ Timeout lors de l'exécution de BattleNET pour kicker {player_name}")
    except Exception as e:
        print(f"❌ Erreur lors de l'exécution de BattleNET pour kicker {player_name}: {e}")
        traceback.print_exc()


# === LANCER LE BOT ===
bot.run(os.getenv("DISCORD_TOKEN"))