from discord.ext import commands

from production.prod_database import ProductionDatabase
from production.task_manager import TaskSupervisor
from production.api_client import APIClient
from production.error_handler import GlobalErrorHandler
from production.performance import PerformanceMonitor
from production.production import ProductionCommands
from production.startup import StartupValidator
from production.shutdown import GracefulShutdown
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("production")


class ProductionCog(commands.Cog):
    """Root cog for the Production Infrastructure Engine.

    Owns the TaskSupervisor and APIClient lifecycles.
    Child cogs are registered directly in ``setup()`` to avoid nested
    ``add_cog()`` calls and ensure clean extension load/unload lifecycle.
    """

    def __init__(self, bot, db: ProductionDatabase, task_supervisor: TaskSupervisor, api_client: APIClient):
        self.bot = bot
        self.db = db
        self.task_supervisor = task_supervisor
        self.api_client = api_client

    async def cog_load(self):
        # Pre-startup validation — not a child cog, runs inline.
        await StartupValidator.run_checks(self.db)

    async def cog_unload(self):
        await GracefulShutdown.execute(self.bot, self.task_supervisor, self.api_client)


async def setup(bot):
    """Register the Production Infrastructure Engine and all sub-modules."""
    db = ProductionDatabase(bot.db)
    await db.init_schema()

    task_supervisor = TaskSupervisor(db)
    api_client = APIClient()

    # Expose for global access by other modules
    bot.task_supervisor = task_supervisor
    bot.api_client = api_client

    await bot.add_cog(ProductionCog(bot, db, task_supervisor, api_client))
    await bot.add_cog(GlobalErrorHandler(bot))
    await bot.add_cog(PerformanceMonitor(bot, db))
    await bot.add_cog(ProductionCommands(bot, db))

    log.info("Production Infrastructure Engine loaded (4 cogs).")
