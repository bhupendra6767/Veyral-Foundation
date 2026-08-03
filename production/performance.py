import time
import discord
from discord.ext import commands
from production.prod_database import ProductionDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("production")

class PerformanceMonitor(commands.Cog):
    """Tracks command latency, database query times, and cache hit ratios."""
    
    def __init__(self, bot, db: ProductionDatabase):
        self.bot = bot
        self.db = db
        
    @commands.Cog.listener()
    async def on_app_command_completion(self, interaction: discord.Interaction, command: discord.app_commands.Command):
        # Calculate latency from interaction creation
        latency_ms = (discord.utils.utcnow() - interaction.created_at).total_seconds() * 1000
        await self.db.log_performance(f"cmd_{command.name}", latency_ms)
        
    @commands.Cog.listener()
    async def on_command_completion(self, ctx: commands.Context):
        latency_ms = (discord.utils.utcnow() - ctx.message.created_at).total_seconds() * 1000
        await self.db.log_performance(f"cmd_prefix_{ctx.command.name}", latency_ms)

