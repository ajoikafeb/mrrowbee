# MrRowbee

![icon](asset/icon.png)

**MrRowbee** is a custom Discord bot for managing Telegram channel forwarding, hosting the monthly Guess My Monthly game, and tracking Kick/Shuffle usernames via Lamelist.

---

## Features

### 1. Telegram Forward
Forward messages from Telegram channels to Discord automatically using a Telegram user account (Telethon).

| Command | Description |
|---------|-------------|
| `/forward add <@name>` | Register a Telegram channel |
| `/forward test [channel]` | Test forward the last message |
| `/forward config [channel] [#discord] [@role]` | View or update forwarding config |

- Auto-forwards new messages in real-time
- Only **text** and **photos** are forwarded (documents, videos, audio skipped)
- Promo codes (uppercase + digits) auto-wrapped in backticks for easy copy
- Link embeds suppressed

---

### 2. Guess My Monthly (![banner](asset/banner.png))

Monthly guessing game where members guess the final monthly amount in USD.

| Command | Description |
|---------|-------------|
| `/gmm start [@role]` | Start the game (admin only) |
| `/gmm end <target> [@role]` | End game, find closest guess (admin only) |
| `/gmm entries` | List all submitted entries |

**Rules:**
- One guess per member (duplicate attempts get ❌)
- Guess in USD (numbers only): `1234.56`, `$826`, `8.000`, `88,12`
- Closest guess wins; earliest submission breaks ties
- All entries are **cleared** when the game ends

![end banner](asset/001.png)

---

### 3. Lamelist
Track Kick and Shuffle username pairs with pagination.

| Command | Description |
|---------|-------------|
| `/lamelist add kick:<str> shuffle:<str>` | Add a username pair |
| `/lamelist list` | View all entries with pagination |

- Duplicate detection (by Kick or Shuffle username) shows existing entry with timestamp

---

## Project Structure

```
├── main.py                 # Entry point
├── config.json             # Data storage
├── .env                    # Credentials (DISCORD_TOKEN, API_ID, API_HASH)
├── .env.example            # Template credentials
├── .gitignore
├── requirements.txt
├── README.md
├── asset/                  # Images (icon.png, banner.png, 001.png)
├── storage/                # Temp files (Telegram attachments)
├── telegram_session/       # Telethon session (auto-generated)
└── cogs/
    ├── forward_cog.py      # /forward commands
    ├── tele_handler.py     # Telegram auto-forward listener
    ├── gmm_cog.py          # /gmm game
    └── lamelist_cog.py     # /lamelist manager
```

## Setup

**Requirements:** Python 3.12+

1. Install: `pip install -r requirements.txt`
2. Copy `.env.example` → `.env`, fill in:
   - `DISCORD_TOKEN` — Discord bot token
   - `API_ID` / `API_HASH` — from [my.telegram.org](https://my.telegram.org)
3. Run: `python main.py`
4. On first run, enter your Telegram phone number + OTP code

> ⚠️ `.env` and `telegram_session/` are gitignored — your secrets stay local.
