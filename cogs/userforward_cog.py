import os
import re
import asyncio
import discord
from discord import app_commands
from discord.ext import commands
from config_utils import load_guild_config, save_guild_config
from cogs.tele_handler import _send_via_user

_CODE_RE = re.compile(r'^[A-Z0-9]{3,20}$')


async def _safe_defer(interaction: discord.Interaction):
    try:
        await interaction.response.defer(ephemeral=True)
    except (discord.errors.NotFound, discord.errors.InteractionResponded):
        pass


async def _safe_send(interaction: discord.Interaction, content):
    try:
        await interaction.followup.send(content)
    except (discord.errors.NotFound, discord.errors.InteractionResponded):
        pass


def _format_codes(text: str) -> str:
    lines = text.split('\n')
    result = []
    for line in lines:
        if _CODE_RE.match(line.strip()):
            result.append(f'`{line.strip()}`')
        else:
            result.append(line)
    return '\n'.join(result)


class AddMultiView(discord.ui.View):
    def __init__(self, channel_id, options):
        super().__init__(timeout=120)
        self.channel_id = channel_id
        self.add_item(AddMultiSelect(options))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


class AddMultiSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder='Select channels...', min_values=1, max_values=len(options), options=options)

    async def callback(self, interaction: discord.Interaction):
        config = load_guild_config(interaction.guild.id)
        user_channels = config.setdefault('user_telegram_channels', {})
        cid = int(self.view.channel_id)

        added = []
        skipped = []
        for ch in self.values:
            if ch in user_channels:
                skipped.append(ch)
            else:
                user_channels[ch] = {'discord_channel_id': cid, 'enabled': True}
                added.append(ch)

        if added:
            save_guild_config(interaction.guild.id, config)

        msg = []
        if added:
            msg.append(f'✅ Added: {", ".join(added)}')
        if skipped:
            msg.append(f'⏭️ Already exist: {", ".join(skipped)}')
        await interaction.response.edit_message(content='\n'.join(msg) if msg else 'Nothing added.', view=None)


class UserForwardCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _channel_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        config = load_guild_config(interaction.guild.id)
        channels = config.get('user_telegram_channels', {})
        choices = []
        if 'all' in current.lower():
            choices.append(app_commands.Choice(name='All channels', value='all'))
        for ch in channels:
            if current.lower() in ch.lower():
                choices.append(app_commands.Choice(name=ch, value=ch))
            if len(choices) >= 25:
                break
        if not choices:
            choices.append(app_commands.Choice(name='All channels', value='all'))
        return choices[:25]

    async def _dialog_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        parts = current.rsplit(',', 1)
        prefix = parts[0] + ',' if len(parts) > 1 else ''
        seg = parts[-1].strip()

        config = load_guild_config(interaction.guild.id)
        seen = set()
        choices = []
        for ch in list(config.get('telegram_channels', {})) + list(config.get('user_telegram_channels', {})):
            ch = '@' + ch if not ch.startswith('@') else ch
            if ch not in seen:
                if not seg or seg.lower() in ch.lower():
                    choices.append(app_commands.Choice(name=ch, value=prefix + ch))
                    seen.add(ch)
        return choices[:25]

    uf = app_commands.Group(name='userforward', description='Forward via your Discord account (user token)')

    @uf.command(name='add', description='Add Telegram channel(s) — comma-separated for multiple')
    @app_commands.describe(channels='Telegram channel(s) — comma-separated (e.g. @a,@b)', channel_id='Target Discord channel ID')
    @app_commands.autocomplete(channels=_dialog_autocomplete)
    async def add(self, interaction: discord.Interaction, channels: str, channel_id: str):
        await _safe_defer(interaction)

        if not channel_id.isdigit():
            await interaction.followup.send('channel_id must be a numeric Discord channel ID.')
            return
        if not self.bot.user_token:
            await interaction.followup.send('USER_TOKEN not set in .env')
            return

        raw = [c.strip() for c in channels.split(',') if c.strip()]
        raw = [('@' + c if not c.startswith('@') else c) for c in raw]

        config = load_guild_config(interaction.guild.id)
        user_channels = config.setdefault('user_telegram_channels', {})

        added = []
        skipped = []
        failed = []
        for ch in raw:
            if ch in user_channels:
                skipped.append(ch)
                continue
            try:
                await self.bot.tele_client.get_entity(ch)
            except Exception as e:
                failed.append(f'{ch} ({e})')
                continue
            user_channels[ch] = {'discord_channel_id': int(channel_id), 'enabled': True}
            added.append(ch)

        if added:
            save_guild_config(interaction.guild.id, config)

        parts = []
        if added:
            parts.append(f'✅ Added: {", ".join(added)}')
        if skipped:
            parts.append(f'⏭️ Skipped (already exist): {", ".join(skipped)}')
        if failed:
            parts.append(f'❌ Failed: {", ".join(failed)}')
        await interaction.followup.send('\n'.join(parts) if parts else 'Nothing to add.')

    @uf.command(name='addmulti', description='Add multiple channels via select menu')
    @app_commands.describe(channel_id='Target Discord channel ID')
    async def addmulti(self, interaction: discord.Interaction, channel_id: str):
        await _safe_defer(interaction)

        if not channel_id.isdigit():
            await interaction.followup.send('channel_id must be numeric.')
            return
        if not self.bot.user_token:
            await interaction.followup.send('USER_TOKEN not set in .env')
            return

        config = load_guild_config(interaction.guild.id)
        existing = config.get('user_telegram_channels', {})
        available = []
        for ch in config.get('telegram_channels', {}):
            if ch not in existing:
                available.append(ch)

        if not available:
            await interaction.followup.send('No new channels to add. All bot-forward channels are already in user-forward.')
            return

        if len(available) > 25:
            await interaction.followup.send(f'Too many channels ({len(available)}). Max 25 per select. Add them in batches.')
            return

        opts = [discord.SelectOption(label=ch, value=ch) for ch in available]
        view = AddMultiView(channel_id, opts)
        await interaction.followup.send('Select channels to add:', view=view)

    async def _test_one(self, channel, config, interaction):
        user_channels = config.get('user_telegram_channels', {})
        cfg = user_channels.get(channel)
        if not cfg or not cfg.get('discord_channel_id'):
            return f'{channel}: no channel ID set'
        token = self.bot.user_token
        if not token:
            return f'{channel}: USER_TOKEN not set'
        try:
            entity = await self.bot.tele_client.get_entity(channel)
            async for msg in self.bot.tele_client.iter_messages(entity, limit=1):
                text_part = _format_codes(msg.text) if msg.text else ''
                photo_path = None
                if msg.photo:
                    os.makedirs('storage', exist_ok=True)
                    photo_path = await msg.download_media(file='storage/')
                full_text = f"Test forward from {channel}:" + ('\n' + text_part if text_part else '')
                if text_part:
                    await _send_via_user(token, cfg['discord_channel_id'], content=full_text)
                if photo_path:
                    await _send_via_user(token, cfg['discord_channel_id'], file_path=photo_path)
                break
            return f'{channel}: OK'
        except Exception as e:
            return f'{channel}: {e}'

    async def _set_enabled(self, interaction: discord.Interaction, channel: str, state: bool):
        await _safe_defer(interaction)

        config = load_guild_config(interaction.guild.id)
        user_channels = config.get('user_telegram_channels', {})
        if not user_channels:
            await interaction.followup.send('No user-forward channels yet. Use /userforward add.')
            return

        if channel.lower() == 'all':
            for ch in user_channels:
                if isinstance(user_channels[ch], dict):
                    user_channels[ch]['enabled'] = state
            save_guild_config(interaction.guild.id, config)
            action = 'enabled' if state else 'disabled'
            await interaction.followup.send(f'{action.capitalize()} all {len(user_channels)} channel(s).')
            return

        if not channel.startswith('@'):
            channel = '@' + channel
        cfg = user_channels.get(channel)
        if cfg is None:
            await interaction.followup.send(f'{channel} not registered.')
            return
        if not isinstance(cfg, dict):
            cfg = user_channels[channel] = {'discord_channel_id': cfg}
        cfg['enabled'] = state
        save_guild_config(interaction.guild.id, config)
        action = 'enabled' if state else 'disabled'
        await interaction.followup.send(f'{channel} {action}.')

    @uf.command(name='enable', description='Enable user-forwarding for a Telegram channel or all')
    @app_commands.describe(channel='Telegram channel or "all"')
    @app_commands.autocomplete(channel=_channel_autocomplete)
    async def enable(self, interaction: discord.Interaction, channel: str):
        await self._set_enabled(interaction, channel, True)

    @uf.command(name='disable', description='Disable user-forwarding for a Telegram channel or all')
    @app_commands.describe(channel='Telegram channel or "all"')
    @app_commands.autocomplete(channel=_channel_autocomplete)
    async def disable(self, interaction: discord.Interaction, channel: str):
        await self._set_enabled(interaction, channel, False)

    @uf.command(name='test', description='Test forward last message from Telegram channel')
    @app_commands.describe(channel='Telegram channel or "all" for all channels')
    @app_commands.autocomplete(channel=_channel_autocomplete)
    async def test(self, interaction: discord.Interaction, channel: str = None):
        await _safe_defer(interaction)

        config = load_guild_config(interaction.guild.id)
        user_channels = config.get('user_telegram_channels', {})
        if not user_channels:
            await interaction.followup.send('No user-forward channels yet. Use /userforward add.')
            return

        if channel and channel.lower() == 'all':
            results = await asyncio.gather(*[self._test_one(ch, config, interaction) for ch in user_channels])
            msg = '**Test all results:**\n' + '\n'.join(results)
            await interaction.followup.send(msg)
            return

        if channel:
            if not channel.startswith('@'):
                channel = '@' + channel
            if channel not in user_channels:
                await interaction.followup.send(f'{channel} not registered.')
                return
            target_key = channel
        else:
            target_key = next(iter(user_channels))

        result = await self._test_one(target_key, config, interaction)
        await interaction.followup.send(result)

    @uf.command(name='remove', description='Remove a Telegram channel from user-forward list')
    @app_commands.describe(channel='Telegram channel to remove or "all" for all')
    @app_commands.autocomplete(channel=_channel_autocomplete)
    async def remove(self, interaction: discord.Interaction, channel: str):
        await _safe_defer(interaction)

        config = load_guild_config(interaction.guild.id)
        user_channels = config.get('user_telegram_channels', {})

        if channel.lower() == 'all':
            if not user_channels:
                await interaction.followup.send('No channels to remove.')
                return
            count = len(user_channels)
            config['user_telegram_channels'] = {}
            save_guild_config(interaction.guild.id, config)
            await interaction.followup.send(f'Removed all {count} channel(s) from user-forward list.')
            return

        if not channel.startswith('@'):
            channel = '@' + channel
        if channel not in user_channels:
            await interaction.followup.send(f'{channel} not registered.')
            return

        del user_channels[channel]
        save_guild_config(interaction.guild.id, config)
        await interaction.followup.send(f'{channel} removed from user-forward list.')

    @uf.command(name='list', description='List all user-forward channels')
    async def list_channels(self, interaction: discord.Interaction):
        await _safe_defer(interaction)

        config = load_guild_config(interaction.guild.id)
        user_channels = config.get('user_telegram_channels', {})
        if not user_channels:
            await interaction.followup.send('No user-forward channels configured.')
            return

        lines = ['**User-Forward Channels:**']
        for tg_ch, cfg in user_channels.items():
            cid = cfg.get('discord_channel_id') if isinstance(cfg, dict) else cfg
            state = '🟢' if (isinstance(cfg, dict) and cfg.get('enabled', True)) else '🔴'
            try:
                dc_ch = interaction.guild.get_channel(int(cid))
            except (TypeError, ValueError):
                dc_ch = None
            dc_name = dc_ch.mention if dc_ch else str(cid)
            lines.append(f'{state} {tg_ch} → {dc_name}')
        await _safe_send(interaction, '\n'.join(lines))


async def setup(bot):
    await bot.add_cog(UserForwardCog(bot))
