import os
import re
import discord
from discord import app_commands
from discord.ext import commands
from config_utils import load_guild_config, save_guild_config

_CODE_RE = re.compile(r'^[A-Z0-9]{3,20}$')


async def _edit(interaction: discord.Interaction, **kwargs):
    try:
        await interaction.response.edit_message(**kwargs)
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


class ForwardConfigView(discord.ui.View):
    def __init__(self, guild_id, config):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.config = config
        channels = list(config['telegram_channels'])
        if channels:
            self.add_item(ChannelSelect(channels))
            self.add_item(GlobalToggleButton(channels, config))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True

    def list_embed(self):
        embed = discord.Embed(title='Forward Config', color=discord.Color.blue())
        if not self.config['telegram_channels']:
            embed.description = 'No channels yet. Use `/forward add <@channel>` first.'
            return embed
        for ch, cfg in self.config['telegram_channels'].items():
            dc = f'<#{cfg["discord_channel_id"]}>' if cfg.get('discord_channel_id') else 'not set'
            rl = f'<@&{cfg["role_id"]}>' if cfg.get('role_id') else 'not set'
            status = '🟢' if cfg.get('enabled', True) else '🔴'
            embed.add_field(name=f'{status} {ch}', value=f'Discord: {dc}\nRole: {rl}', inline=False)
        return embed

    def detail_embed(self, channel):
        cfg = self.config['telegram_channels'][channel]
        dc = f'<#{cfg["discord_channel_id"]}>' if cfg.get('discord_channel_id') else 'not set'
        rl = f'<@&{cfg["role_id"]}>' if cfg.get('role_id') else 'not set'
        state = 'Enabled' if cfg.get('enabled', True) else 'Disabled'
        embed = discord.Embed(title=f'Config: {channel}', color=discord.Color.green() if cfg.get('enabled', True) else discord.Color.red())
        embed.add_field(name='Status', value=state, inline=False)
        embed.add_field(name='Discord channel', value=dc, inline=False)
        embed.add_field(name='Role', value=rl, inline=False)
        return embed

    async def show_list(self, interaction):
        view = ForwardConfigView(self.guild_id, self.config)
        await _edit(interaction, embed=view.list_embed(), view=view)

    async def show_detail(self, interaction, channel):
        view = ChannelDetailView(self, channel)
        await _edit(interaction, embed=self.detail_embed(channel), view=view)


class ChannelSelect(discord.ui.Select):
    def __init__(self, channels):
        opts = [discord.SelectOption(label=ch[:100], value=ch) for ch in channels[:25]]
        super().__init__(placeholder='Select a channel to view/edit', min_values=1, max_values=1, options=opts)

    async def callback(self, interaction: discord.Interaction):
        await self.view.show_detail(interaction, self.values[0])


class ChannelDetailView(discord.ui.View):
    def __init__(self, parent, channel):
        super().__init__(timeout=300)
        self.parent = parent
        self.channel = channel
        self.add_item(SetDiscordButton())
        self.add_item(SetRoleButton())
        self.add_item(ToggleButton(parent.config['telegram_channels'][channel].get('enabled', True)))
        self.add_item(RemoveButton())
        self.add_item(BackButton())

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True

    def update(self, **changes):
        cfg = self.parent.config['telegram_channels'][self.channel]
        cfg.update(changes)
        save_guild_config(self.parent.guild_id, self.parent.config)

    async def refresh(self, interaction):
        await _edit(interaction, embed=self.parent.detail_embed(self.channel), view=self)


class ToggleButton(discord.ui.Button):
    def __init__(self, enabled):
        super().__init__(
            label='Disable' if enabled else 'Enable',
            style=discord.ButtonStyle.success if enabled else discord.ButtonStyle.secondary,
        )

    async def callback(self, interaction: discord.Interaction):
        detail = self.view
        cfg = detail.parent.config['telegram_channels'][detail.channel]
        cfg['enabled'] = not cfg.get('enabled', True)
        save_guild_config(detail.parent.guild_id, detail.parent.config)
        self.label = 'Disable' if cfg['enabled'] else 'Enable'
        self.style = discord.ButtonStyle.success if cfg['enabled'] else discord.ButtonStyle.secondary
        await detail.refresh(interaction)


class GlobalToggleButton(discord.ui.Button):
    def __init__(self, channels, config):
        super().__init__(style=discord.ButtonStyle.secondary)
        self.config = config
        self._sync(channels)

    def _sync(self, channels):
        self.enabled_state = any(not self.config['telegram_channels'][ch].get('enabled', True) for ch in channels)
        self.label = 'Enable All' if self.enabled_state else 'Disable All'
        self.style = discord.ButtonStyle.success if self.enabled_state else discord.ButtonStyle.danger

    async def callback(self, interaction: discord.Interaction):
        view = self.view
        for ch in view.config['telegram_channels']:
            view.config['telegram_channels'][ch]['enabled'] = not self.enabled_state
        save_guild_config(view.guild_id, view.config)
        await view.show_list(interaction)


class SetDiscordButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label='Set Discord', style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction):
        opts = [discord.SelectOption(label=f'#{c.name}'[:100], value=str(c.id)) for c in interaction.guild.text_channels[:25]]
        if not opts:
            await _edit(interaction, content='No text channels in this guild.', view=self.view)
            return
        await _edit(interaction, view=TargetPickerView(self.view, opts, 'discord'))


class SetRoleButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label='Set Role', style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction):
        roles = [r for r in interaction.guild.roles if not r.is_default()]
        opts = [discord.SelectOption(label=f'@{r.name}'[:100], value=str(r.id)) for r in roles[:25]]
        if not opts:
            await _edit(interaction, content='No roles in this guild.', view=self.view)
            return
        await _edit(interaction, view=TargetPickerView(self.view, opts, 'role'))


class TargetPickerView(discord.ui.View):
    def __init__(self, detail_view, options, kind):
        super().__init__(timeout=300)
        self.detail_view = detail_view
        self.kind = kind
        self.add_item(TargetSelect(options, kind))
        self.add_item(BackButton(to_detail=detail_view))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


class TargetSelect(discord.ui.Select):
    def __init__(self, options, kind):
        ph = 'Select Discord channel' if kind == 'discord' else 'Select role'
        super().__init__(placeholder=ph, min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        detail = self.view.detail_view
        value = int(self.values[0])
        if self.view.kind == 'discord':
            detail.update(discord_channel_id=value)
        else:
            detail.update(role_id=value)
        await detail.refresh(interaction)


class RemoveButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label='Remove', style=discord.ButtonStyle.danger)
        self.confirming = False

    async def callback(self, interaction: discord.Interaction):
        detail = self.view
        if not self.confirming:
            self.confirming = True
            self.label = 'Confirm remove?'
            await _edit(interaction, view=detail)
            return
        del detail.parent.config['telegram_channels'][detail.channel]
        save_guild_config(detail.parent.guild_id, detail.parent.config)
        await detail.parent.show_list(interaction)


class BackButton(discord.ui.Button):
    def __init__(self, to_detail=None):
        super().__init__(label='Back', style=discord.ButtonStyle.secondary)
        self.to_detail = to_detail

    async def callback(self, interaction: discord.Interaction):
        if self.to_detail is not None:
            await self.to_detail.refresh(interaction)
        else:
            await self.view.parent.show_list(interaction)


class ForwardCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _channel_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        config = load_guild_config(interaction.guild.id)
        return [
            app_commands.Choice(name=ch, value=ch)
            for ch in config['telegram_channels']
            if current.lower() in ch.lower()
        ][:25]

    forward = app_commands.Group(name='forward', description='Telegram channel forward management')

    @forward.command(name='add', description='Add Telegram channel to forward list')
    @app_commands.describe(channel='Telegram channel username (e.g. @channel_name)')
    async def add_channel(self, interaction: discord.Interaction, channel: str):
        await interaction.response.defer(ephemeral=True)

        if not channel.startswith('@'):
            channel = '@' + channel

        config = load_guild_config(interaction.guild.id)
        if channel in config['telegram_channels']:
            await interaction.followup.send(f'{channel} already registered.')
            return

        tele_client = self.bot.tele_client
        try:
            await tele_client.get_entity(channel)
            config['telegram_channels'][channel] = {
                "discord_channel_id": None,
                "role_id": None,
                "enabled": True
            }
            save_guild_config(interaction.guild.id, config)
            await interaction.followup.send(f'Channel {channel} successfully added!')
        except Exception as e:
            await interaction.followup.send(f'Failed: {e}')

    @forward.command(name='test', description='Test forward last message from Telegram channel')
    @app_commands.describe(channel='Telegram channel (optional, defaults to first configured)')
    @app_commands.autocomplete(channel=_channel_autocomplete)
    async def test_forward(self, interaction: discord.Interaction, channel: str = None):
        await interaction.response.defer(ephemeral=True)

        config = load_guild_config(interaction.guild.id)
        if not config['telegram_channels']:
            await interaction.followup.send('No channels yet. Use /add channel.')
            return

        if channel:
            if not channel.startswith('@'):
                channel = '@' + channel
            if channel not in config['telegram_channels']:
                await interaction.followup.send(f'{channel} not registered.')
                return
            target_key = channel
        else:
            target_key = None
            for ch in config['telegram_channels']:
                if config['telegram_channels'][ch].get('discord_channel_id'):
                    target_key = ch
                    break
            if not target_key:
                target_key = next(iter(config['telegram_channels']))

        cfg = config['telegram_channels'][target_key]
        target_dc_id = cfg.get('discord_channel_id')
        if not target_dc_id:
            lines = ['**Channel List:**']
            for ch, c in config['telegram_channels'].items():
                dc = f'<#{c["discord_channel_id"]}>' if c.get('discord_channel_id') else 'not set'
                rl = f'<@&{c["role_id"]}>' if c.get('role_id') else 'not set'
                lines.append(f'{ch} → Discord: {dc}, Role: {rl}')
            lines.append('Use /config to configure.')
            await interaction.followup.send('\n'.join(lines))
            return

        target_channel = self.bot.get_channel(int(target_dc_id))
        if not target_channel:
            await interaction.followup.send('Target Discord channel not found.')
            return

        tele_client = self.bot.tele_client
        try:
            entity = await tele_client.get_entity(target_key)
            async for msg in tele_client.iter_messages(entity, limit=1):
                prefix = f"Test forward from {target_key}:"
                text_part = _format_codes(msg.text) if msg.text else ''
                photo_part = None
                if msg.photo:
                    os.makedirs('storage', exist_ok=True)
                    photo_part = await msg.download_media(file='storage/')

                am = discord.AllowedMentions(roles=True)
                if text_part and photo_part:
                    await target_channel.send(f"{prefix}\n{text_part}", file=discord.File(photo_part), suppress_embeds=True, allowed_mentions=am)
                elif text_part:
                    await target_channel.send(f"{prefix}\n{text_part}", suppress_embeds=True, allowed_mentions=am)
                elif photo_part:
                    await target_channel.send(prefix, file=discord.File(photo_part), suppress_embeds=True, allowed_mentions=am)
                break
            await interaction.followup.send(f'Last message from {target_key} sent to {target_channel.mention}.')
        except Exception as e:
            await interaction.followup.send(f'Failed: {e}')

    @forward.command(name='remove', description='Remove a Telegram channel from forward list')
    @app_commands.describe(channel='Telegram channel to remove')
    @app_commands.autocomplete(channel=_channel_autocomplete)
    async def remove_channel(self, interaction: discord.Interaction, channel: str):
        await interaction.response.defer(ephemeral=True)

        if not channel.startswith('@'):
            channel = '@' + channel

        config = load_guild_config(interaction.guild.id)
        if channel not in config['telegram_channels']:
            await interaction.followup.send(f'{channel} not registered.')
            return

        del config['telegram_channels'][channel]
        save_guild_config(interaction.guild.id, config)
        await interaction.followup.send(f'{channel} removed from forward list.')

    @forward.command(name='config', description='View all configs or update a Telegram channel')
    @app_commands.describe(
        telegram_channel='Telegram channel (leave empty to see all)',
        discord_channel='Target Discord channel',
        role='Role to mention (optional)'
    )
    @app_commands.autocomplete(telegram_channel=_channel_autocomplete)
    async def config(
        self,
        interaction: discord.Interaction,
        telegram_channel: str = None,
        discord_channel: discord.TextChannel = None,
        role: discord.Role = None
    ):
        await interaction.response.defer(ephemeral=True)
        config = load_guild_config(interaction.guild.id)

        if not telegram_channel and not discord_channel and not role:
            if not config['telegram_channels']:
                await interaction.followup.send('No channels yet. Use /add channel.')
                return
            view = ForwardConfigView(interaction.guild.id, config)
            await interaction.followup.send(embed=view.list_embed(), view=view)
            return

        if not telegram_channel:
            await interaction.followup.send('Specify telegram_channel or leave all empty to see list.')
            return

        if not telegram_channel.startswith('@'):
            telegram_channel = '@' + telegram_channel

        if telegram_channel not in config['telegram_channels']:
            await interaction.followup.send(f'{telegram_channel} not registered. Use /add channel.')
            return

        changed = []
        if discord_channel:
            config['telegram_channels'][telegram_channel]['discord_channel_id'] = discord_channel.id
            changed.append(f'Discord channel → {discord_channel.mention}')
        if role:
            config['telegram_channels'][telegram_channel]['role_id'] = role.id
            changed.append(f'Role → {role.mention}')

        if not changed:
            cfg = config['telegram_channels'][telegram_channel]
            dc = f'<#{cfg["discord_channel_id"]}>' if cfg.get('discord_channel_id') else 'not set'
            rl = f'<@&{cfg["role_id"]}>' if cfg.get('role_id') else 'not set'
            await interaction.followup.send(f'**Config {telegram_channel}**\nDiscord: {dc}\nRole: {rl}')
            return

        save_guild_config(interaction.guild.id, config)
        await interaction.followup.send(f'Updated: {", ".join(changed)}')


async def setup(bot):
    await bot.add_cog(ForwardCog(bot))
