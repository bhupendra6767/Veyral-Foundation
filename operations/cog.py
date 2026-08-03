from discord.ext import commands

from operations.ops_database import OperationsDatabase
from operations.metrics import MetricsSystem
from operations.health import HealthMonitor
from operations.diagnostics import DiagnosticsSystem
from operations.recommendations import RecommendationEngine
from operations.reports import ReportsSystem
from operations.dashboard import DashboardSystem
from operations.scheduler import OperationsScheduler
from operations.operations import OperationsCommands
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("operations")


class OperationsCog(commands.Cog):
    """Root cog for the Operations Intelligence module.

    Child cogs are registered directly in ``setup()`` to avoid nested
    ``add_cog()`` calls and ensure clean extension load/unload lifecycle.
    """

    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db


async def setup(bot):
    """Register the Operations Intelligence Engine and all sub-modules."""
    db = OperationsDatabase(bot.db)
    await db.init_schema()

    await bot.add_cog(OperationsCog(bot, db))
    await bot.add_cog(MetricsSystem(bot, db))
    await bot.add_cog(HealthMonitor(bot, db))
    await bot.add_cog(DiagnosticsSystem(bot, db))
    await bot.add_cog(RecommendationEngine(bot, db))
    await bot.add_cog(ReportsSystem(bot, db))
    await bot.add_cog(DashboardSystem(bot, db))
    await bot.add_cog(OperationsScheduler(bot, db))
    await bot.add_cog(OperationsCommands(bot, db))

    log.info("Operations Intelligence Engine loaded (9 cogs).")
