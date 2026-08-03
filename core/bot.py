import discord
from discord.ext import commands
import sys
import time

from core.config import ConfigManager
from core.logger import LoggerSystem
from core.database import DatabaseManager
from core.health import HealthMonitor
from core.exceptions import ExceptionHandler

class VeyraBot(commands.AutoShardedBot):
    """Custom Bot class representing the core of Veyra."""
    def __init__(self, config: ConfigManager):
        intents = discord.Intents.default()
        # Necessary intents for community management
        intents.members = True
        intents.message_content = True
        
        super().__init__(command_prefix="v!", intents=intents, help_command=None)
        
        self.config = config
        self.start_time = time.time()
        
        self.db = DatabaseManager(self.config.database_name)
        self.health = HealthMonitor()
        
        # Setup Logging
        LoggerSystem.setup(self.config.logging_level)
        self.log = LoggerSystem.get_logger("startup")
        self.sys_log = LoggerSystem.get_logger("system")
        
        # Bind Exception Handler
        self.tree.on_error = ExceptionHandler.on_app_command_error

    async def setup_hook(self):
        """Initializes resources before bot starts taking events."""
        self.log.info("Starting Veyra Enterprise initialization sequence...")
        
        # Initialize Database
        await self.db.connect()

        # Run schema migrations
        from core.migrations import run_migrations
        await run_migrations(self.db)
        
        # Register core modules to Health Monitor
        self.health.register_module("DatabaseManager")
        self.health.register_module("ConfigManager")
        self.health.register_module("LoggerSystem")
        self.health.register_module("ExceptionHandler")
        
        # Load Cogs
        self.log.info("Loading extensions...")
        extensions = [
            "infrastructure.cog",
            "security.cog",
            "community.cog",
            "support.cog",
            "content.cog",
            "operations.cog",
            "production.cog",
            "release.cog"
        ]
        
        for ext in extensions:
            try:
                await self.load_extension(ext)
                self.log.info(f"✓ Loaded extension: {ext}")
            except Exception as e:
                self.log.exception(f"✗ Failed to load extension '{ext}' — bot will continue without it: {e}")
        self.health.register_module("InfrastructureEngine")
        self.health.register_module("VeyraShield")
        self.health.register_module("CommunityExperience")
        self.health.register_module("SupportOperations")
        self.health.register_module("ContentIntelligence")
        self.health.register_module("OperationsIntelligence")
        self.health.register_module("ProductionEngine")
        self.health.register_module("ReleaseIntegration")
        
        # Startup report
        loaded = [e for e in extensions if self.get_cog(e.split(".")[-1].replace("_", "").capitalize()) is not None]
        all_cogs = list(self.cogs.keys())
        self.log.info(
            f"Extension loading complete: {len(all_cogs)} cog(s) registered — "
            + ", ".join(all_cogs)
        )

        # Sync Slash Commands
        self.log.info("Synchronizing slash commands...")
        cmds = self.tree.get_commands()
        self.log.info(f"Slash commands to sync: {[c.name for c in cmds]}")
        await self.tree.sync()
        self.log.info(f"Slash commands synchronized ({len(cmds)} top-level command(s)).")

    async def on_ready(self):
        """Called when the bot is fully ready and connected."""
        db_latency = await self.db.measure_latency()
        
        diagnostics = self.get_startup_diagnostics(db_latency)
        
        self.log.info("=== Veyra Enterprise Foundation Startup Diagnostics ===")
        for key, val in diagnostics.items():
            self.log.info(f"{key}: {val}")
        self.log.info("=====================================================")
        
        await self.change_presence(activity=discord.Game(name=self.config.bot_status))
        self.log.info("Veyra is online and ready.")

    async def close(self):
        """Graceful shutdown hook."""
        self.sys_log.info("Initiating graceful shutdown sequence...")
        await self.db.close()
        await super().close()
        self.sys_log.info("Shutdown complete.")

    def get_startup_diagnostics(self, db_latency: float) -> dict:
        """Collects startup metrics and module information."""
        sys_metrics = self.health.get_system_metrics()
        
        return {
            "Python Version": sys.version.split()[0],
            "discord.py Version": discord.__version__,
            "SQLite Version": "3 (aiosqlite)",
            "RAM Limit (Total)": f"{sys_metrics['ram_total_mb']:.2f} MB",
            "Current RAM Usage": f"{sys_metrics['ram_usage_mb']:.2f} MB",
            "Database Latency": f"{db_latency:.2f} ms",
            "Discord API Latency": f"{self.latency * 1000:.2f} ms",
            "Environment": self.config.environment,
            "Loaded Modules": sys_metrics['loaded_modules'],
            "Registered Slash Commands": len(self.tree.get_commands()),
            "Startup Time": f"{(time.time() - self.start_time):.2f}s",
            "Version": self.config.version,
            "Build Number": self.config.build_number
        }
