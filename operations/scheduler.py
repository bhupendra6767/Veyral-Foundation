import discord
from discord.ext import commands, tasks
from operations.ops_database import OperationsDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("operations")

class OperationsScheduler(commands.Cog):
    """Non-blocking background scheduler for operations engine."""
    
    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    async def cog_load(self):
        self.ops_loop.start()

    def cog_unload(self):
        self.ops_loop.cancel()

    @tasks.loop(hours=1)
    async def ops_loop(self):
        """Runs hourly health snapshots and triggers recommendations."""
        try:
            health_cog = self.bot.get_cog("HealthMonitor")
            if health_cog:
                await health_cog.record_snapshot()

            rec_cog = self.bot.get_cog("RecommendationEngine")
            if rec_cog:
                for guild in self.bot.guilds:
                    try:
                        await rec_cog.generate_recommendations(guild.id)
                    except Exception as e:
                        log.error(f"RecommendationEngine error for guild {guild.id}: {e}")
        except Exception as e:
            log.error(f"OperationsScheduler loop error: {e}")

    @ops_loop.before_loop
    async def before_ops(self):
        await self.bot.wait_until_ready()
