import os
import json
import asyncio
import logging
from logging.handlers import RotatingFileHandler
from dotenv import load_dotenv
import discord
from discord.ext import commands
from telethon import TelegramClient, events
from config_utils import save_guild_config

load_dotenv()

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)-8s %(name)s: %(message)s')
handler = RotatingFileHandler('bot.log', maxBytes=5*1024*1024, backupCount=3, encoding='utf-8')
handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)-8s %(name)s: %(message)s'))
logging.getLogger('').addHandler(handler)
logger = logging.getLogger(__name__)

DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
USER_TOKEN = os.getenv('USER_TOKEN')
API_ID = int(os.getenv('API_ID'))
API_HASH = os.getenv('API_HASH')
SESSION_PATH = os.getenv('SESSION_PATH', 'telegram_session/user')

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix='!', intents=intents)

async def main():
    tele_client = TelegramClient(SESSION_PATH, API_ID, API_HASH)
    keep_alive = None
    try:
        await tele_client.start()
        logger.info("Telegram client started")

        bot.tele_client = tele_client
        bot.user_token = USER_TOKEN

        async def keep_telegram_alive():
            while True:
                await tele_client.run_until_disconnected()
                logger.warning('Telegram disconnected - reconnecting in 10s')
                await asyncio.sleep(10)
                try:
                    await tele_client.connect()
                except Exception as e:
                    logger.error('Telegram reconnect failed: %s', e)

        keep_alive = asyncio.create_task(keep_telegram_alive())

        for file in os.listdir('cogs'):
            if file.endswith('.py') and file != '__init__.py':
                await bot.load_extension(f'cogs.{file[:-3]}')
                logger.info('Loaded cog: cogs.%s', file[:-3])

        @bot.event
        async def on_ready():
            for guild in bot.guilds:
                guild_config_path = f'config/{guild.id}.json'
                if not os.path.exists(guild_config_path):
                    if os.path.exists('config.json'):
                        with open('config.json') as f:
                            data = json.load(f)
                        save_guild_config(guild.id, data)
                        os.rename('config.json', 'config.json.migrated')
                        logger.info(f'Migrated config.json to {guild_config_path}')
                        break
                await bot.tree.sync(guild=guild)
            await bot.tree.sync()
            logger.info(f'Bot online as {bot.user} | {len(bot.guilds)} guild(s) | Slash commands synced')

        await bot.start(DISCORD_TOKEN)
    except KeyboardInterrupt:
        pass
    finally:
        if keep_alive:
            keep_alive.cancel()
        await tele_client.disconnect()
        await bot.close()

if __name__ == '__main__':
    asyncio.run(main())
