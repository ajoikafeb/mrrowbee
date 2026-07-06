import os
import re
import discord
from discord.ext import commands
from telethon import events
from config_utils import iter_all_configs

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


class TeleHandler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def forward_handler(self, event):
        chat = await event.get_chat()
        username = getattr(chat, 'username', None)
        if username:
            username = '@' + username
        if not username:
            return

        for guild_id, config in iter_all_configs():
            cfg = config.get('telegram_channels', {}).get(username)
            if not cfg:
                continue

            channel_id = cfg.get('discord_channel_id')
            role_id = cfg.get('role_id')
            if not channel_id:
                continue

            channel = self.bot.get_channel(int(channel_id))
            if not channel:
                continue

            try:
                text_content = _format_codes(event.text) if event.text else ''
                role_part = f'<@&{role_id}>' if role_id else ''
                sent = False

                allowed_mentions = discord.AllowedMentions(roles=True) if role_id else None

                if text_content:
                    msg = (role_part + '\n' + text_content) if role_part else text_content
                    await channel.send(msg, suppress_embeds=True, allowed_mentions=allowed_mentions)
                    sent = True

                if event.photo:
                    os.makedirs('storage', exist_ok=True)
                    path = await event.download_media(file='storage/')
                    if sent:
                        await channel.send(file=discord.File(path), suppress_embeds=True, allowed_mentions=allowed_mentions)
                    else:
                        await channel.send(role_part, file=discord.File(path), suppress_embeds=True, allowed_mentions=allowed_mentions)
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
