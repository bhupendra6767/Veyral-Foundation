import discord
from discord.ext import commands
from operations.ops_database import OperationsDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("operations")

class DiagnosticsSystem(commands.Cog):
    """Runs automated diagnostics to validate system configurations and detect broken dependencies."""
    
    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    async def run_diagnostics(self, guild: discord.Guild) -> dict:
        """Validates all subsystem configurations for a specific guild."""
        results = {
            "database": True,
            "community_channels": [],
            "support_channels": [],
            "permissions": True,
            "errors": []
        }
        
        # Database Validation
        try:
            await self.db.db.execute("SELECT 1")
        except Exception as e:
            results["database"] = False
            results["errors"].append(f"Database unavailable: {e}")
            
        # Community Channels
        comm_cog = self.bot.get_cog("CommunityCog")
        if comm_cog:
            settings = await comm_cog.db.get_settings(guild.id)
            for key, val in settings.items():
                if key.endswith("_channel_id") and val:
                    channel = guild.get_channel(val)
                    if not channel:
                        results["community_channels"].append(f"Missing channel for {key}")
                        results["errors"].append(f"Community config references missing channel ID {val}")

        # Basic Bot Permissions
        me = guild.me
        if me is None:
            results["errors"].append("Bot member object unavailable — guild may not be fully cached yet.")
            return results
        if not me.guild_permissions.administrator:
            results["permissions"] = False
            results["errors"].append("Bot lacks Administrator permissions, which may break enterprise features.")
            
        return results
