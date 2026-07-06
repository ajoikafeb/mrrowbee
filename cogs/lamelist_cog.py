import json
import os
from datetime import datetime
import discord
from discord import app_commands
from discord.ext import commands

CONFIG_PATH = 'config.json'


def load_config():
    if not os.path.exists(CONFIG_PATH):
        return {}
    with open(CONFIG_PATH, 'r') as f:
        return json.load(f)


def save_config(data):
    with open(CONFIG_PATH, 'w') as f:
        json.dump(data, f, indent=2)


class LamelistView(discord.ui.View):
    def __init__(self, entries, items_per_page=10):
        super().__init__(timeout=120)
        self.entries = entries
        self.items_per_page = items_per_page
        self.current_page = 0
        self.max_page = max(0, (len(entries) - 1) // items_per_page)
        self.update_buttons()

    def update_buttons(self):
        self.prev_button.disabled = self.current_page == 0
        self.next_button.disabled = self.current_page >= self.max_page

    def get_page_embed(self):
        start = self.current_page * self.items_per_page
        end = start + self.items_per_page
        page_entries = self.entries[start:end]

        lines = []
        for i, e in enumerate(page_entries, start + 1):
            lines.append(f'{i}. Kick: `{e["kick"]}` — Shuffle: `{e["shuffle"]}` — {e["added_at"]}')

        embed = discord.Embed(
            title='Lamelist',
            description='\n'.join(lines) if lines else 'Empty',
            color=discord.Color.blurple()
        )
        embed.set_footer(text=f'Page {self.current_page + 1}/{self.max_page + 1} | Total: {len(self.entries)}')
        return embed

    @discord.ui.button(label='◀', style=discord.ButtonStyle.secondary)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page -= 1
        self.update_buttons()
        await interaction.response.edit_message(embed=self.get_page_embed(), view=self)

    @discord.ui.button(label='▶', style=discord.ButtonStyle.secondary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page += 1
        self.update_buttons()
        await interaction.response.edit_message(embed=self.get_page_embed(), view=self)


class LamelistCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    lamelist = app_commands.Group(name='lamelist', description='Lamelist manager')

    @lamelist.command(name='add', description='Add kick + shuffle username to the list')
    @app_commands.describe(kick='Kick username', shuffle='Shuffle username')
    async def lamelist_add(self, interaction: discord.Interaction, kick: str, shuffle: str):
        config = load_config()
        entries = config.get('lamelist', [])

        for entry in entries:
            if entry['kick'].lower() == kick.lower():
                await interaction.response.send_message(
                    f'Kick username `{kick}` was added on `{entry["added_at"]}` with Shuffle username `{entry["shuffle"]}`',
                    ephemeral=True
                )
                return
            if entry['shuffle'].lower() == shuffle.lower():
                await interaction.response.send_message(
                    f'Shuffle username `{shuffle}` was added on `{entry["added_at"]}` with Kick username `{entry["kick"]}`',
                    ephemeral=True
                )
                return

        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        entries.append({
            'kick': kick,
            'shuffle': shuffle,
            'added_at': now,
            'added_by': interaction.user.id
        })
        config['lamelist'] = entries
        save_config(config)
        await interaction.response.send_message(
            f'Kick `{kick}` — Shuffle `{shuffle}` successfully added!',
            ephemeral=True
        )

    @lamelist.command(name='list', description='Show the lamelist')
    async def lamelist_list(self, interaction: discord.Interaction):
        config = load_config()
        entries = config.get('lamelist', [])

        if not entries:
            await interaction.response.send_message('Lamelist is empty.', ephemeral=True)
            return

        view = LamelistView(entries)
        await interaction.response.send_message(embed=view.get_page_embed(), view=view)


async def setup(bot):
    await bot.add_cog(LamelistCog(bot))
