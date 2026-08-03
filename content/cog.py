"""
Content Intelligence Engine — root cog and setup.
"""
from discord.ext import commands

from content.content_database import ContentDatabase
from content.routing import RoutingSystem
from content.scheduler import ContentScheduler
from content.content import ContentCommands
from content.connectors import ConnectorManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")


class ContentCog(commands.Cog):
    """Root cog for the Content Intelligence Engine."""

    def __init__(self, bot, db: ContentDatabase):
        self.bot = bot
        self.db  = db


async def setup(bot):
    """Register the Content Intelligence Engine and all sub-cogs."""
    db      = ContentDatabase(bot.db)
    await db.init_schema()

    routing   = RoutingSystem(bot, db)
    scheduler = ContentScheduler(bot, db, routing)
    commands  = ContentCommands(bot, db)

    # Expose the connector on the bot for /server status live checks
    connector = ConnectorManager()
    await connector.init_session()
    bot._content_connector = connector

    await bot.add_cog(ContentCog(bot, db))
    await bot.add_cog(commands)
    await bot.add_cog(scheduler)

    log.info("Content Intelligence Engine loaded (ContentCog + ContentCommands + ContentScheduler).")
