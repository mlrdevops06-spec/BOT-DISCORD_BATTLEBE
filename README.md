# 🚀 Guide de Configuration et Lancement du Bot

## 📋 Prérequis

1. **Python 3.8+** installé
2. **BattleNET client.exe** présent dans le dossier `BattleNET-1.3.4\BattleNET client\bin\Release\`
3. **Fichier `steam_discord.json`** présent dans le même dossier que `bot.py`

## 🔧 Installation des dépendances

Ouvrez un terminal PowerShell dans le dossier du projet et exécutez :

```powershell
python -m pip install -r requirements.txt
```

Ou installez manuellement :

```powershell
python -m pip install discord.py python-dotenv
```

## ⚙️ Configuration

### Option 1 : Variables d'environnement système

Définissez les variables d'environnement suivantes dans Windows :

```powershell
# Discord
$env:DISCORD_TOKEN="votre_token_discord"
$env:GUILD_ID="1417233265546367011"
$env:VPP_CHANNEL_ID="1439942817798426654"

# Voice Channels (séparés par des virgules)
$env:VOICE_CHANNEL_IDS="1417423806716182619,1417243508930248895,1417243596796727386"

# Whitelist Steam IDs (séparés par des virgules)
$env:WHITELIST_STEAM_IDS="76561198207165013,76561198317293678"

# BattleNET
$env:BATTLE_NET_HOST="79.137.79.2"
$env:BATTLE_NET_PORT="2405"
$env:BATTLE_NET_PASSWORD="votre_mot_de_passe_battlenet"
$env:BATTLE_NET_CLIENT_PATH="C:\Users\Administrator\Desktop\BOT-DISCORD_BATTLEBE\BattleNET-1.3.4\BattleNET client\bin\Release\BattleNET client.exe"
```

### Option 2 : Fichier .env (recommandé)

Créez un fichier `.env` à la racine du projet avec le contenu suivant :

```env
# Discord Configuration
DISCORD_TOKEN=votre_token_discord_ici
GUILD_ID=1417233265546367011
VPP_CHANNEL_ID=1439942817798426654

# Voice Channels (séparés par des virgules)
VOICE_CHANNEL_IDS=1417423806716182619,1417243508930248895,1417243596796727386

# Whitelist Steam IDs (séparés par des virgules - ces joueurs ne seront JAMAIS kickés)
WHITELIST_STEAM_IDS=76561198207165013,76561198317293678

# BattleNET Configuration
BATTLE_NET_HOST=79.137.79.2
BATTLE_NET_PORT=2405
BATTLE_NET_PASSWORD=votre_mot_de_passe_battlenet_ici
BATTLE_NET_CLIENT_PATH=C:\Users\Administrator\Desktop\BOT-DISCORD_BATTLEBE\BattleNET-1.3.4\BattleNET client\bin\Release\BattleNET client.exe
```

⚠️ **Important** : Le fichier `.env` ne doit PAS être commité dans Git (il est déjà dans `.gitignore`).

## 🎯 Variables requises

| Variable | Description | Exemple |
|----------|-------------|---------|
| `DISCORD_TOKEN` | Token du bot Discord | `MTIzNDU2Nzg5MDEyMzQ1Njc4OQ...` |
| `GUILD_ID` | ID du serveur Discord | `1417233265546367011` |
| `VPP_CHANNEL_ID` | ID du channel à surveiller | `1439942817798426654` |
| `VOICE_CHANNEL_IDS` | IDs des channels vocaux autorisés (séparés par virgules) | `1417423806716182619,1417243508930248895,1417243596796727386` |
| `WHITELIST_STEAM_IDS` | SteamIDs whitelistés (séparés par virgules) | `76561198207165013,76561198317293678` |
| `BATTLE_NET_HOST` | Adresse IP du serveur DayZ | `79.137.79.2` |
| `BATTLE_NET_PORT` | Port BattleNET | `2405` |
| `BATTLE_NET_PASSWORD` | Mot de passe BattleNET | `votre_mot_de_passe` |
| `BATTLE_NET_CLIENT_PATH` | Chemin complet vers `BattleNET client.exe` | `C:\...\BattleNET client.exe` |

## 🚀 Lancement du bot

Une fois la configuration terminée, lancez le bot avec :

```powershell
python bot.py
```

Le bot affichera :
- ✅ Connexion réussie à Discord
- 📊 Channel surveillé et channels vocaux autorisés
- 🔍 Détection des messages de connexion de joueurs

## 🔍 Vérification

Le bot est prêt si vous voyez dans les logs :

```
INFO | Logged in as BotName (ID: 123456789)
INFO | Monitoring channel 1439942817798426654 and voice channels (1417423806716182619, 1417243508930248895, 1417243596796727386)
```

## ⚠️ Dépannage

### Erreur : "Missing required environment variable"
→ Vérifiez que toutes les variables sont définies (voir liste ci-dessus)

### Erreur : "BattleNET client not found"
→ Vérifiez le chemin dans `BATTLE_NET_CLIENT_PATH` et que le fichier existe

### Erreur : "steam_discord.json not found"
→ Vérifiez que le fichier `steam_discord.json` est dans le même dossier que `bot.py`

### Le bot ne détecte pas les messages
→ Vérifiez que :
1. Le bot a les permissions de lire les messages dans le channel
2. L'ID du channel (`VPP_CHANNEL_ID`) est correct
3. Les intents Discord sont activés dans le Developer Portal

## 📝 Notes importantes

- Les SteamIDs whitelistés (`WHITELIST_STEAM_IDS`) ne seront **JAMAIS** kickés, même s'ils ne sont pas sur Discord
- Le bot surveille uniquement le channel spécifié dans `VPP_CHANNEL_ID`
- Le format de message attendu est : `[Pseudo](https://steamcommunity.com/profiles/<steam_id>) joined the server! **x/60**`
- Le bot vérifie automatiquement si un joueur est dans un channel vocal autorisé avant de le kicker

