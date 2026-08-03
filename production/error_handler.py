import discord
from discord.ext import commands
from core.logger import LoggerSystem
import traceback

log = LoggerSystem.get_logger("production")

class GlobalErrorHandler(commands.Cog):
    """Centralized error handling and structured logging."""
    
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError):
        """Handle prefix command errors."""
        if isinstance(error, commands.CommandNotFound):
            return
            
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(f"❌ Missing Permissions: {', '.join(error.missing_permissions)}")
            return
            
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send("❌ This command cannot be used in private messages.")
            return

        log.error(f"Command Error in {ctx.command}: {error}")
        
    @commands.Cog.listener()
    async def on_error(self, event, *args, **kwargs):
        """Handle standard event errors."""
        err = traceback.format_exc()
        log.error(f"Event Error in {event}:\n{err}")

