import re
import logging
from datetime import datetime, timezone
import discord
from discord import app_commands
from discord.ext import commands, tasks
from config_utils import iter_all_configs
from cogs.tele_handler import _send_via_user

logger = logging.getLogger(__name__)

_CODE_RE = re.compile(r'^[A-Z0-9]{3,20}$')
_INLINE_RE = re.compile(r'`([A-Z0-9]{3,20})`')


def _extract_text(text):
    """Extract (code, summary) pairs from a Telegram message. Summary = non-code lines after the code."""
    entries, seen, after = [], set(), None
    for line in (text or '').split('\n'):
        cands = [line.strip().strip('`').strip()]
        cands += _INLINE_RE.findall(line)
        code = next((c for c in cands if _CODE_RE.match(c)), None)
        if code:
            if code not in seen:
                seen.add(code)
                entries.append([code, []])
                after = entries[-1][1]
        elif after is not None:
            s = line.strip()
            if s:
                after.append(s)
    return [(code, _summarize(summary)) for code, summary in entries]


def _summarize(lines):
    text = ' '.join(lines)
    return text[:100] + ('...' if len(text) > 100 else '')


def _recap_text(codes, date_str):
    lines = [f'Daily recaps {date_str} - {len(codes)} code(s):']
    for i, (c, summary) in enumerate(codes, 1):
        line = f'{i}. `{c}`'
        if summary:
            line += f' - {summary}'
        lines.append(line)
    return '\n'.join(lines)


def _chunks(text, size=3900):
    chunks, cur = [], ''
    for line in text.split('\n'):
        if cur and len(cur) + 1 + len(line) > size:
            chunks.append(cur)
            cur = line
        else:
            cur = f'{cur}\n{line}' if cur else line
    if cur:
        chunks.append(cur)
    return chunks


def _recap_parts(codes, date_str):
    parts = _chunks(_recap_text(codes, date_str))
    for i in range(1, len(parts)):
        parts[i] = f'Daily codes (continued)\n{parts[i]}'
    return parts


class RecapCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.recap_loop.start()

    def cog_unload(self):
        self.recap_loop.cancel()

    @tasks.loop(hours=24)
    async def recap_loop(self):
        await self.run_recap()

    @recap_loop.before_loop
    async def _wait_ready(self):
        await self.bot.wait_until_ready()

    async def _targets(self):
        targets = {}
        for _, config in iter_all_configs():
            for tg, cfg in config.get('user_telegram_channels', {}).items():
                cid = cfg.get('discord_channel_id') if isinstance(cfg, dict) else cfg
                if cid:
                    targets.setdefault(int(cid), set()).add(tg)
        return targets

    async def run_recap(self):
        token = self.bot.user_token
        client = self.bot.tele_client
        if not token or not client:
            logger.warning('recap skipped: USER_TOKEN or tele_client missing')
            return None
        targets = await self._targets()
        now = datetime.now(timezone.utc)
        date_str = now.strftime('%Y-%m-%d')
        since = now.replace(hour=0, minute=0, second=0, microsecond=0)
        results = []
        for cid, tg_channels in targets.items():
            try:
                codes, seen = [], set()
                for tg in tg_channels:
                    entity = await client.get_entity(tg)
                    async for msg in client.iter_messages(entity):
                        if msg.date and msg.date < since:
                            break
                        for code, summary in _extract_text(msg.text):
                            if code not in seen:
                                seen.add(code)
                                codes.append((code, summary))
                if codes:
                    for part in _recap_parts(codes, date_str):
                        status = await _send_via_user(token, cid, content=part)
                        if status > 299:
                            raise RuntimeError(f'HTTP {status}')
                results.append((cid, len(codes)))
                logger.info('recap %s: %d codes to %s', date_str, len(codes), cid)
            except Exception as e:
                logger.error('recap failed for %s: %s', cid, e)
                results.append((cid, -1))
        return results

    @app_commands.command(name='recap', description='Send today\'s code recap from Telegram channels')
    async def recap(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not self.bot.user_token:
            await interaction.followup.send('USER_TOKEN not set in .env')
            return
        results = await self.run_recap()
        if not results:
            await interaction.followup.send('No user-forward channels configured.')
            return
        lines = [f'<#{cid}>: {n} kode' if n >= 0 else f'<#{cid}>: gagal' for cid, n in results]
        await interaction.followup.send('Recap terkirim:\n' + '\n'.join(lines))


async def setup(bot):
    await bot.add_cog(RecapCog(bot))
