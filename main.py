import os
import asyncio
import logging
from dotenv import load_dotenv
import discord
from discord.ext import commands
from telethon import TelegramClient, events

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
API_ID = int(os.getenv('API_ID'))
API_HASH = os.getenv('API_HASH')
SESSION_PATH = os.getenv('SESSION_PATH', 'telegram_session/user')

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix='!', intents=intents)
tele_client = TelegramClient(SESSION_PATH, API_ID, API_HASH)

async def main():
    try:
        await tele_client.start()
        logger.info("Telegram client started")

        bot.tele_client = tele_client

        await bot.load_extension('cogs.forward_cog')
        await bot.load_extension('cogs.tele_handler')
        await bot.load_extension('cogs.gmm_cog')
        await bot.load_extension('cogs.lamelist_cog')

        @bot.event
        async def on_ready():
            await bot.tree.sync()
            logger.info(f'Bot online as {bot.user} | Slash commands synced')

        await bot.start(DISCORD_TOKEN)
    except KeyboardInterrupt:
        pass
    finally:
        await tele_client.disconnect()
        await bot.close()

if __name__ == '__main__':
    asyncio.run(main())
