import json
import os
import re
import discord
from discord.ext import commands
from telethon import events

CONFIG_PATH = 'config.json'

_CODE_RE = re.compile(r'^[A-Z0-9]{3,20}$')


def _format_codes(text: str) -> str:
    lines = text.split('\n')
    result = []
    for line in lines:
        if _CODE_RE.match(line.strip()):
            result.append(f'`{line.strip()}`')
        else:
            result.append(line)
    return '\n'.join(result)


def load_config():
    if not os.path.exists(CONFIG_PATH):
        return {"telegram_channels": {}}
    with open(CONFIG_PATH, 'r') as f:
        return json.load(f)


class TeleHandler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def forward_handler(self, event):
        config = load_config()
        chat = await event.get_chat()
        username = getattr(chat, 'username', None)
        if username:
            username = '@' + username

        if not username or username not in config['telegram_channels']:
            return

        cfg = config['telegram_channels'][username]
        channel_id = cfg.get('discord_channel_id')
        role_id = cfg.get('role_id')

        if not channel_id:
            return

        channel = self.bot.get_channel(int(channel_id))
        if not channel:
            return

        content = ''
        if role_id:
            content = f'<@&{role_id}>'

        try:
            text_content = _format_codes(event.text) if event.text else ''
            role_part = content  # may be '' or '<@&role>'
            sent = False

            if text_content:
                msg = (role_part + '\n' + text_content) if role_part else text_content
                await channel.send(msg, suppress_embeds=True)
                sent = True

            if event.photo:
                os.makedirs('storage', exist_ok=True)
                path = await event.download_media(file='storage/')
                if sent:
                    await channel.send(file=discord.File(path), suppress_embeds=True)
                else:
                    await channel.send(role_part, file=discord.File(path), suppress_embeds=True)
                sent = True

            if not sent:
                return
        except Exception as e:
            print(f'Forward error for {username}: {e}')

    @commands.Cog.listener()
    async def on_ready(self):
        if hasattr(self.bot, '_tele_handler_reg'):
            return
        self.bot._tele_handler_reg = True
        self.bot.tele_client.add_event_handler(self.forward_handler, events.NewMessage)
        print('Telethon event handler registered')


async def setup(bot):
    await bot.add_cog(TeleHandler(bot))
