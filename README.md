# 📚 Bot Discord BattleNET - Documentation

## 🎯 **Objectif du Bot**

Bot Discord qui vérifie que les joueurs connectés au serveur DayZ sont présents dans les channels vocaux Discord autorisés. Si un joueur n'est pas dans un channel vocal autorisé, il est automatiquement kické du serveur de jeu.

---

## ⚙️ **Fonctionnalités**

### 1. **Surveillance des connexions de joueurs (CFCloud)**
- Surveille le channel webhook CFCloud (`1438647226573258892`)
- Détecte quand un joueur rejoint le serveur DayZ (message "joined from")
- Vérifie si le joueur est dans un des channels vocaux autorisés
- Kick automatique si le joueur n'est pas dans un channel vocal

### 2. **Surveillance des déconnexions Discord**
- Détecte quand un membre quitte le serveur Discord (`on_member_remove`)
- Détecte quand un joueur quitte un channel vocal (via logs Discord)
- Kick automatique du joueur s'il est connecté au serveur de jeu

### 3. **Gestion des channels vocaux autorisés**
- 3 channels vocaux autorisés :
  - `1417423806716182619` (Channel vocal 1)
  - `1417243508930248895` (Channel vocal 2)
  - `1417243596796727386` (Channel vocal 3)

---

## 📁 **Fichiers nécessaires**

### `bot.py`
Fichier principal du bot contenant toute la logique.

### `steam_discord.json`
Mapping entre les noms de joueurs (in-game), SteamID et DiscordID.

**Format :**
```json
{
    "NomJoueur": {
        "steamId": "76561198...",
        "discordId": "123456789..."
    }
}
```

### `BattleNET client.exe`
Client BattleNET pour exécuter les commandes RCON sur le serveur DayZ.

---

## 🔧 **Configuration**

### **IDs Discord** (lignes 17-24)
```python
GUILD_ID = 1417233265546367011
VOICE_CHANNEL_IDS = [1417423806716182619, 1417243508930248895, 1417243596796727386]
WEBHOOK_CHANNEL_ID = 1438647226573258892
VOICE_LOG_CHANNEL_ID = 1420468072934019242
```

### **Configuration BattleNET** (lignes 26-30)
```python
BATTLE_NET_HOST = "79.137.79.2"
BATTLE_NET_PORT = 2405
BATTLE_NET_PASSWORD = "f4cabde91a25c16fe71f01ede1c2e044"
BATTLE_NET_CLIENT_PATH = r"C:\Users\Administrator\Desktop\BOT-DISCORD_BATTLEBE\BattleNET-1.3.4\BattleNET client\bin\Release\BattleNET client.exe"
```

---

## 🔄 **Fonctionnement détaillé**

### **1. Connexion d'un joueur au serveur DayZ**

1. CFCloud envoie un webhook dans le channel `WEBHOOK_CHANNEL_ID`
2. Le bot détecte le message avec "joined from"
3. Extraction du nom du joueur depuis le message
4. Recherche dans `steam_discord.json` pour obtenir SteamID et DiscordID
5. Vérification si le membre Discord est dans un des channels vocaux autorisés
6. Si non → kick avec la raison "Vous devez être présent sur le vocal Discord"

### **2. Déconnexion d'un joueur du Discord**

**Option A : Quitte le serveur Discord**
- Event `on_member_remove` déclenché
- Recherche du joueur dans le mapping par DiscordID
- Kick si le joueur est connecté au serveur de jeu

**Option B : Quitte un channel vocal**
- Discord envoie un message dans le channel de logs (`VOICE_LOG_CHANNEL_ID`)
- Le bot détecte "vient de quitter" ou "déconnexion"
- Extraction de l'ID Discord depuis la mention dans l'embed
- Recherche du joueur dans le mapping
- Kick si le joueur est connecté au serveur de jeu

### **3. Fonction de kick BattleNET**

1. Récupération de la liste des joueurs connectés (`players`)
2. Recherche du numéro du joueur dans la liste
3. Exécution de la commande `kick <numéro> "raison"`
4. Logs détaillés de chaque étape

---

## 📊 **Logs et Debug**

Le bot affiche des logs détaillés :
- ✅ Connexions et déconnexions détectées
- 👤 Noms de joueurs extraits
- 🔍 Recherche dans le mapping
- ⛔ Joueurs kickés
- ❌ Erreurs éventuelles

**Logs spéciaux pour le channel de logs vocaux :**
- Affichage complet des embeds reçus
- Détection des patterns de déconnexion
- Extraction des IDs Discord

---

## 🚀 **Lancement**

```bash
python bot.py
```

Le bot :
1. Charge le mapping `steam_discord.json`
2. Se connecte à Discord
3. Affiche les channels surveillés
4. Commence la surveillance

---

## ⚠️ **Prérequis**

- Python 3.x
- Bibliothèques : `discord.py`
- Token Discord du bot (ligne 437)
- Accès RCON au serveur DayZ
- BattleNET client installé et accessible
- Fichier `steam_discord.json` avec les mappings

---

## 🔐 **Sécurité**

⚠️ **Attention** : Le token Discord est en clair dans le code (ligne 437). Pour la production, utilisez des variables d'environnement.

---

## 📝 **Notes importantes**

- Le bot ne kick que lors des notifications "joined from" (pas "kicked", "left", etc.)
- Le bot vérifie 3 channels vocaux autorisés
- Si un joueur n'est pas dans le mapping, il n'est pas kické (pas de SteamID)
- Le bot vérifie toujours si le joueur est connecté avant de kicker

---

## 📦 **Structure du projet**

```
BOT-DISCORD_BATTLEBE/
├── bot.py                    # Fichier principal du bot
├── steam_discord.json        # Mapping joueurs/SteamID/DiscordID
├── README.md                 # Cette documentation
└── BattleNET-1.3.4/          # Client BattleNET
    └── BattleNET client/
        └── bin/
            └── Release/
                └── BattleNET client.exe
```

---

**Version :** 1.0  
**Dernière mise à jour :** 2025-11-14

