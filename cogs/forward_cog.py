import os
import re
import discord
from discord import app_commands
from discord.ext import commands
from config_utils import load_guild_config, save_guild_config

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


class DeleteChannelView(discord.ui.View):
    def __init__(self, options):
        super().__init__(timeout=60)
        self.add_item(DeleteChannelSelect(options))


class DeleteChannelSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder='Select a channel to clear config...', min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        channel = self.values[0]
        config = load_guild_config(interaction.guild.id)
        if channel not in config['telegram_channels']:
            await interaction.response.edit_message(content=f'{channel} not found.', view=None)
            return
        config['telegram_channels'][channel] = {"discord_channel_id": None, "role_id": None}
        save_guild_config(interaction.guild.id, config)
        await interaction.response.edit_message(content=f'Config for {channel} cleared (Discord channel & role reset).', view=None)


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
                "role_id": None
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
                else:
                    pass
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
            embed = discord.Embed(title='Forward Config List', color=discord.Color.blue())
            opts = []
            for ch, cfg in config['telegram_channels'].items():
                dc = f'<#{cfg["discord_channel_id"]}>' if cfg.get('discord_channel_id') else 'not set'
                rl = f'<@&{cfg["role_id"]}>' if cfg.get('role_id') else 'not set'
                embed.add_field(name=ch, value=f'Discord: {dc}\nRole: {rl}', inline=False)
                dc_plain = interaction.guild.get_channel(cfg['discord_channel_id']).name if cfg.get('discord_channel_id') and interaction.guild.get_channel(cfg['discord_channel_id']) else 'not set'
                role = interaction.guild.get_role(cfg['role_id']) if cfg.get('role_id') else None
                role_name = f'@{role.name}' if role else 'not set'
                label = f'{ch} → #{dc_plain}'
                opts.append(discord.SelectOption(label=label[:100], value=ch, description=f'Role: {role_name}'))
            view = DeleteChannelView(opts)
            await interaction.followup.send(embed=embed, view=view)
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
