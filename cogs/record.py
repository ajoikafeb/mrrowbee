import sqlite3
import logging
from datetime import datetime
import discord
from discord import app_commands
from discord.ext import commands

logger = logging.getLogger(__name__)

DB_PATH = 'records.db'


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('''CREATE TABLE IF NOT EXISTS records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kick_username TEXT NOT NULL UNIQUE,
        shuffle_username TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL
    )''')
    conn.commit()
    return conn


class RecordCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        get_db().close()

    record = app_commands.Group(name='record', description='Record Kick/Shuffle accounts')

    def _fetch(self, sql, params=()):
        conn = get_db()
        try:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def _execute(self, sql, params=()):
        conn = get_db()
        try:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur
        finally:
            conn.close()

    @record.command(name='add', description='Add a Kick + Shuffle account record')
    @app_commands.describe(kick_username='Kick username', shuffle_username='Shuffle username')
    async def record_add(self, interaction: discord.Interaction, kick_username: str, shuffle_username: str):
        row = self._fetch(
            'SELECT * FROM records WHERE kick_username = ? OR shuffle_username = ?',
            (kick_username, shuffle_username)
        )
        if row:
            r = row[0]
            embed = discord.Embed(title='⚠️ Record Already Exists', color=discord.Color.orange())
            embed.add_field(name='No', value=str(r['id']), inline=False)
            embed.add_field(name='Kick Username', value=r['kick_username'], inline=True)
            embed.add_field(name='Shuffle Username', value=r['shuffle_username'], inline=True)
            embed.add_field(name='Recorded', value=r['created_at'], inline=False)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        today = datetime.now().strftime('%Y-%m-%d')
        cur = self._execute(
            'INSERT INTO records (kick_username, shuffle_username, created_at) VALUES (?, ?, ?)',
            (kick_username, shuffle_username, today)
        )
        embed = discord.Embed(title='✅ Record Saved', color=discord.Color.green())
        embed.add_field(name='No', value=str(cur.lastrowid), inline=False)
        embed.add_field(name='Kick Username', value=kick_username, inline=True)
        embed.add_field(name='Shuffle Username', value=shuffle_username, inline=True)
        embed.add_field(name='Recorded', value=today, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info('Record added: %s / %s (#%d)', kick_username, shuffle_username, cur.lastrowid)

    @record.command(name='check', description='Find record by Kick or Shuffle username')
    @app_commands.describe(username='Kick or Shuffle username to search')
    async def record_check(self, interaction: discord.Interaction, username: str):
        rows = self._fetch(
            'SELECT * FROM records WHERE kick_username = ? OR shuffle_username = ?',
            (username, username)
        )
        if not rows:
            await interaction.response.send_message('No record found.', ephemeral=True)
            return

        embed = discord.Embed(title='Record Found', color=discord.Color.blue())
        for r in rows:
            embed.add_field(name='No', value=str(r['id']), inline=False)
            embed.add_field(name='Kick Username', value=r['kick_username'], inline=True)
            embed.add_field(name='Shuffle Username', value=r['shuffle_username'], inline=True)
            embed.add_field(name='Recorded', value=r['created_at'], inline=True)
            embed.add_field(name='\u200b', value='---', inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @record.command(name='remove', description='Remove a record by Kick or Shuffle username')
    @app_commands.describe(username='Kick or Shuffle username to remove')
    async def record_remove(self, interaction: discord.Interaction, username: str):
        rows = self._fetch(
            'SELECT * FROM records WHERE kick_username = ? OR shuffle_username = ?',
            (username, username)
        )
        if not rows:
            await interaction.response.send_message('No record found.', ephemeral=True)
            return

        self._execute(
            'DELETE FROM records WHERE kick_username = ? OR shuffle_username = ?',
            (username, username)
        )
        await interaction.response.send_message(f'✅ Record removed.', ephemeral=True)
        logger.info('Record removed: %s', username)


async def setup(bot):
    await bot.add_cog(RecordCog(bot))
