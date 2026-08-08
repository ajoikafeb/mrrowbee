import time
import discord
from discord import app_commands
from discord.ext import commands
from config_utils import iter_all_configs


def _fmt(seconds):
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f'{h}j {m}m {s}d'


def _state(enabled):
    return '🟢' if enabled else '🔴'


class BotStatCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.started = time.time()

    @app_commands.command(name='botstat', description='Tampilkan status bot, Telegram, dan konfigurasi forward')
    async def botstat(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        tele = self.bot.tele_client
        lines = [
            '**Bot Status**',
            f'Bot: {self.bot.user}',
            f'Ping: {self.bot.latency * 1000:.0f} ms',
            f'Uptime: {_fmt(time.time() - self.started)}',
            f'Guilds: {len(self.bot.guilds)}',
            '',
            '**Telegram**',
            f'Client: {"✅ connected" if tele and tele.is_connected() else "❌ disconnected"}',
            f'User token: {"✅ set" if self.bot.user_token else "❌ missing"}',
        ]

        recap = self.bot.get_cog('RecapCog')
        if recap and recap.recap_loop:
            loop = recap.recap_loop
            nxt = loop.next_iteration
            lines += [
                '',
                '**Recap Harian**',
                f'Loop: {"✅ running" if loop.is_running() else "❌ stopped"}',
                f'Berikutnya: {f"<t:{int(nxt.timestamp())}:R>" if nxt else "?"}',
            ]

        for guild_id, config in iter_all_configs():
            lines += ['', f'**Guild {guild_id}**']
            bf = config.get('telegram_channels', {})
            uf = config.get('user_telegram_channels', {})
            gmm = config.get('gmm', {})
            if bf:
                lines.append('Bot forward:')
                for ch, c in bf.items():
                    dc = f'→ <#{c["discord_channel_id"]}>' if c.get('discord_channel_id') else '(channel belum set)'
                    lines.append(f'  {_state(c.get("enabled", True))} {ch} {dc}')
            else:
                lines.append('Bot forward: -')
            if uf:
                lines.append('User forward:')
                for tg, c in uf.items():
                    cid = c.get('discord_channel_id') if isinstance(c, dict) else c
                    enabled = c.get('enabled', True) if isinstance(c, dict) else True
                    dc = f'→ <#{cid}>' if cid else '(channel belum set)'
                    lines.append(f'  {_state(enabled)} {tg} {dc}')
            else:
                lines.append('User forward: -')
            active = gmm.get('active') if isinstance(gmm, dict) else False
            lines.append(f'GMM: {"✅ active" if active else "❌ nonaktif"}')

        await interaction.followup.send('\n'.join(lines))


async def setup(bot):
    await bot.add_cog(BotStatCog(bot))
