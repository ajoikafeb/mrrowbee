# MrRowbee

![icon](asset/icon.png)

**MrRowbee** is a custom Discord bot for managing Telegram channel forwarding, hosting the monthly Guess My Monthly game, and posting daily code recaps.

---

## Features

### 1. Telegram Forward
Forward messages from Telegram channels to Discord automatically using a Telegram user account (Telethon).

| Command | Description |
|---------|-------------|
| `/forward add <@name>` | Register a Telegram channel |
| `/forward test [channel]` | Test forward the last message |
| `/forward remove <channel>` | Remove a Telegram channel |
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
| `/gmm pick <first> <last> <target> [@role]` | Backup: scan message ID range, pick closest guess |

**Rules:**
- One guess per member (duplicate attempts get ❌)
- Guess in USD (numbers only): `1234.56`, `$826`, `8.000`, `88,12`
- Closest guess wins; earliest submission breaks ties
- All entries are **cleared** when the game ends

![end banner](asset/001.png)

---

### 3. User Forward
Forward via your Discord user account (user token). No role mentions, target by channel ID.

| Command | Description |
|---------|-------------|
| `/userforward add <@names> <channel_id>` | Add channel(s) — comma-separated |
| `/userforward addmulti <channel_id>` | Add multiple channels via select menu |
| `/userforward test [channel]` | Test forward the last message |
| `/userforward remove <channel>` | Remove a channel |
| `/userforward enable/disable <channel|all>` | Toggle forwarding per channel or all |
| `/userforward list` | List all configured channels |

---

### 4. Daily Recap
Daily recap of promo codes sent to the forward channel (from Telegram history).

| Command | Description |
|---------|-------------|
| `/recap` | Post today's recap manually (auto-runs daily) |

---

### 5. Bot Status
| Command | Description |
|---------|-------------|
| `/botstat` | Bot uptime, forward status, recap loop, GMM status |

---

## Project Structure

```
├── main.py                 # Entry point
├── config_utils.py         # Config load/save helpers
├── config/                 # Per-guild config JSONs
├── .env                    # Credentials (DISCORD_TOKEN, API_ID, API_HASH)
├── .env.example            # Template credentials (USER_TOKEN for user-forward)
├── .gitignore
├── requirements.txt
├── README.md
├── asset/                  # Images (icon.png, banner.png, 001.png)
├── storage/                # Temp files (Telegram attachments)
├── telegram_session/       # Telethon session (auto-generated)
└── cogs/
    ├── forward_cog.py      # /forward commands (bot account)
    ├── userforward_cog.py  # /userforward commands (your account)
    ├── tele_handler.py     # Telegram auto-forward listener
    ├── gmm_cog.py          # /gmm game
    ├── recap_cog.py        # /recap daily codes
    └── botstat_cog.py      # /botstat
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
