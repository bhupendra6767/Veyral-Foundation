import discord
from discord.ext import commands
from operations.ops_database import OperationsDatabase
from core.logger import LoggerSystem
import time

log = LoggerSystem.get_logger("operations")

class MetricsSystem(commands.Cog):
    """Tracks global system metrics and aggregates data."""
    
    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    @commands.Cog.listener()
    async def on_command_completion(self, context: commands.Context):
        if context.guild:
            await self.db.log_metric(context.guild.id, 'command_executed', 1)

    @commands.Cog.listener()
    async def on_app_command_completion(self, interaction: discord.Interaction, command: discord.app_commands.Command):
        if interaction.guild:
            await self.db.log_metric(interaction.guild.id, 'command_executed', 1)

    @commands.Cog.listener()
    async def on_command_error(self, context: commands.Context, error: Exception):
        if context.guild:
            await self.db.log_metric(context.guild.id, 'command_failed', 1)
