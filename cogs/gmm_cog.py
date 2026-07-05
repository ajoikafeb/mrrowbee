import json
import os
import re
from collections import Counter
from datetime import datetime
import discord
from discord import app_commands
from discord.ext import commands

CONFIG_PATH = 'config.json'


def parse_amount(raw: str) -> float | None:
    s = raw.replace('$', '').replace(' ', '').strip()
    if not s or not re.search(r'\d', s):
        return None

    if ',' in s:
        parts = s.rsplit(',', 1)
        if len(parts[1]) <= 2:
            s = parts[0] + '.' + parts[1]
        else:
            s = s.replace(',', '')

    if '.' in s:
        parts = s.split('.')
        if len(parts[-1]) == 3:
            s = s.replace('.', '')

    try:
        return float(s)
    except ValueError:
        return None


def find_amount(text: str) -> float | None:
    m = re.search(r'\$[\d,. ]+(?:\d)', text)
    if m:
        val = parse_amount(m.group(0))
        if val is not None:
            return val
    for word in text.replace(',', ' ').split():
        val = parse_amount(word)
        if val is not None and val >= 1:
            return val
    return None


def load_config():
    if not os.path.exists(CONFIG_PATH):
        return {"telegram_channels": {}, "gmm": {"active": False, "channel_id": None, "month": None, "entries": []}}
    with open(CONFIG_PATH, 'r') as f:
        data = json.load(f)
    if 'gmm' not in data:
        data['gmm'] = {"active": False, "channel_id": None, "month": None, "entries": []}
    return data


def save_config(data):
    with open(CONFIG_PATH, 'w') as f:
        json.dump(data, f, indent=2)


async def _admin_only(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message('Only admins can use this command.', ephemeral=True)
        return False
    return True


class GMMCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    gmm = app_commands.Group(name='gmm', description='Guess My Monthly game')

    @gmm.command(name='start', description='Start the guessing game for this month')
    @app_commands.describe(role='Role to mention (optional)')
    async def gmm_start(self, interaction: discord.Interaction, role: discord.Role = None):
        if not await _admin_only(interaction):
            return

        config = load_config()
        month = datetime.now().strftime('%Y-%m')

        config['gmm'] = {
            'active': True,
            'channel_id': interaction.channel_id,
            'month': month,
            'entries': []
        }
        save_config(config)

        msg = (
            f'# 🎯 GUESS MY MONTHLY IS NOW OPEN!\n\n'
            f'## 📌 Rules\n\n'
            f'• Submit **ONE** guess only.\n'
            f'• Guess must be in **USD** (numbers only).\n'
            f'• Once submitted, your guess **cannot be changed**.\n'
            f'• The winner is the member whose guess is **closest** to the actual monthly amount.\n'
            f'• If multiple members have the same closest guess, the earliest submission wins.\n\n'
            f'## 📝 How to Join\n\n'
            f'Simply send your guess in this channel.\n\n'
            f'Example:\n'
            f'`1234.56`\n\n'
            f'⏰ Entries are now OPEN!\n\n'
            f'Good luck everyone! 🍀'
        )
        if role:
            await interaction.response.send_message(role.mention, embed=discord.Embed(description=msg, color=discord.Color.blue()))
        else:
            await interaction.response.send_message(embed=discord.Embed(description=msg, color=discord.Color.blue()))

    @gmm.command(name='end', description='End the game and pick the closest guess')
    @app_commands.describe(target='Target amount (e.g. 250)', role='Role to mention (optional)')
    async def gmm_end(self, interaction: discord.Interaction, target: float, role: discord.Role = None):
        if not await _admin_only(interaction):
            return

        config = load_config()
        gmm = config.get('gmm', {})
        if not gmm.get('active'):
            await interaction.response.send_message('No active game.', ephemeral=True)
            return

        entries = gmm.get('entries', [])
        if not entries:
            await interaction.response.send_message('No entries.', ephemeral=True)
            config['gmm'] = {'active': False, 'channel_id': None, 'month': None, 'entries': []}
            save_config(config)
            return

        user_best = {}
        for e in entries:
            uid = e['user_id']
            dist = abs(e['amount'] - target)
            if uid not in user_best or dist < abs(user_best[uid]['amount'] - target):
                user_best[uid] = e

        ranked = sorted(user_best.values(), key=lambda e: abs(e['amount'] - target))
        top3 = ranked[:3]
        total_unique = len(user_best)

        mention = role.mention if role else ''

        medals = ['🥇', '🥈', '🥉']
        lines = [f'# 🎉 GUESS MY MONTHLY HAS ENDED!\n',
                 f'Thank you to everyone who participated! ❤️\n',
                 f'## 💰 Final Monthly Amount\n',
                 f'**${target:.2f}**\n',
                 f'# 🏆 TOP 3 WINNERS\n']
        for i, e in enumerate(top3):
            u = interaction.guild.get_member(e['user_id'])
            name = u.mention if u else f'<@{e["user_id"]}>'
            diff = e['amount'] - target
            lines.append(f'{medals[i]} **#{i+1}** — {name}')
            lines.append(f'• Guess: **${e["amount"]:.2f}**')
            lines.append(f'• Difference: **${abs(diff):.2f}** ({"above" if diff > 0 else "below" if diff < 0 else "exact"})\n')

        lines.append('━━━━━━━━━━━━━━━━━━━━━━\n')
        lines.append(f'📊 Total Participants: **{total_unique}**\n')
        lines.append(f'Thank you to everyone who joined this month\'s event!\n\n')
        lines.append(f'See you next month, and good luck on the next **Guess My Monthly**! 🚀')

        msg = '\n'.join(lines)

        embed = discord.Embed(description=msg, color=discord.Color.gold())
        try:
            file = discord.File('asset/001.png', filename='001.png')
            embed.set_image(url='attachment://001.png')
            has_file = True
        except Exception:
            file = None
            has_file = False

        if has_file:
            await interaction.response.send_message(mention, embed=embed, file=file)
        else:
            await interaction.response.send_message(mention, embed=embed)

        config['gmm'] = {'active': False, 'channel_id': None, 'month': None, 'entries': []}
        save_config(config)

    @gmm.command(name='entries', description='List all entries')
    async def gmm_entries(self, interaction: discord.Interaction):
        config = load_config()
        gmm = config.get('gmm', {})
        entries = gmm.get('entries', [])

        if not entries:
            await interaction.response.send_message('No entries.', ephemeral=True)
            return

        lines = [f'**GMM {gmm.get("month", "")}** — {len(entries)} entries']
        for e in entries:
            user = interaction.guild.get_member(e['user_id'])
            name = user.display_name if user else f'Unknown ({e["user_id"]})'
            lines.append(f'{name}: ${e["amount"]:.2f}')

        text = '\n'.join(lines)
        if len(text) > 1900:
            text = text[:1900] + '...'

        await interaction.response.send_message(text, ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return

        config = load_config()
        gmm = config.get('gmm', {})
        if not gmm.get('active'):
            return
        if message.channel.id != gmm.get('channel_id'):
            return

        amount = find_amount(message.content)
        if amount is None:
            return

        uid = message.author.id
        if any(e['user_id'] == uid for e in gmm['entries']):
            try:
                await message.add_reaction('❌')
            except Exception:
                pass
            return

        gmm['entries'].append({
            'user_id': uid,
            'username': str(message.author),
            'amount': amount,
            'message_id': message.id
        })
        config['gmm'] = gmm
        save_config(config)

        try:
            await message.add_reaction('✅')
        except Exception:
            pass


async def setup(bot):
    await bot.add_cog(GMMCog(bot))
