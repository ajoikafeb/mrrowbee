import os
import re
import logging
import aiohttp
import discord
from discord.ext import commands
from telethon import events
from config_utils import iter_all_configs

logger = logging.getLogger(__name__)

_API = 'https://discord.com/api/v10'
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


async def _send_via_user(token, channel_id, content=None, file_path=None):
    headers = {'Authorization': token, 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
    url = f'{_API}/channels/{channel_id}/messages'
    async with aiohttp.ClientSession(headers=headers) as session:
        if file_path:
            form = aiohttp.FormData()
            if content:
                form.add_field('content', content)
            form.add_field('file', open(file_path, 'rb'),
                           filename=os.path.basename(file_path))
            async with session.post(url, data=form) as r:
                if r.status > 299:
                    body = await r.text()
                    logger.error('_send_via_user (file) HTTP %s: %s', r.status, body)
                return r.status
        async with session.post(url, json={'content': content or '', 'suppress_embeds': True}) as r:
            if r.status > 299:
                body = await r.text()
                logger.error('_send_via_user (text) HTTP %s: %s', r.status, body)
                logger.error('  channel_id=%s content_len=%d', channel_id, len(content or ''))
            return r.status


async def _forward_bot(event, bot, channel_id, cfg):
    text_content = _format_codes(event.text) if event.text else ''
    photo_path = None
    if event.photo:
        os.makedirs('storage', exist_ok=True)
        photo_path = await event.download_media(file='storage/')

    channel = bot.get_channel(int(channel_id))
    if not channel:
        return
    role_id = cfg.get('role_id')
    role_part = f'<@&{role_id}>' if role_id else ''
    allowed_mentions = discord.AllowedMentions(roles=True) if role_id else None
    sent = False

    if text_content:
        msg = (role_part + '\n' + text_content) if role_part else text_content
        await channel.send(msg, suppress_embeds=True, allowed_mentions=allowed_mentions)
        sent = True
    if photo_path:
        kw = {'file': discord.File(photo_path), 'suppress_embeds': True, 'allowed_mentions': allowed_mentions}
        if sent:
            await channel.send(**kw)
        else:
            await channel.send(role_part or '', **kw)


async def _forward_user(event, token, channel_id):
    if not token:
        return
    text_content = _format_codes(event.text) if event.text else ''
    photo_path = None
    if event.photo:
        os.makedirs('storage', exist_ok=True)
        photo_path = await event.download_media(file='storage/')

    if text_content:
        await _send_via_user(token, channel_id, content=text_content)
    if photo_path:
        await _send_via_user(token, channel_id, file_path=photo_path)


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
            if cfg and cfg.get('discord_channel_id') and cfg.get('enabled', True):
                try:
                    await _forward_bot(event, self.bot, cfg['discord_channel_id'], cfg)
                except Exception as e:
                    print(f'Forward error (bot) for {username}: {e}')

            ucfg = config.get('user_telegram_channels', {}).get(username)
            if ucfg and isinstance(ucfg, dict) and ucfg.get('discord_channel_id') and ucfg.get('enabled', True):
                try:
                    await _forward_user(event, self.bot.user_token, ucfg['discord_channel_id'])
                except Exception as e:
                    print(f'Forward error (user) for {username}: {e}')

    @commands.Cog.listener()
    async def on_ready(self):
        if hasattr(self.bot, '_tele_handler_reg'):
            return
        self.bot._tele_handler_reg = True
        self.bot.tele_client.add_event_handler(self.forward_handler, events.NewMessage)
        print('Telethon event handler registered')


async def setup(bot):
    await bot.add_cog(TeleHandler(bot))
