import discord
import time
from discord.ext import commands
from operations.ops_database import OperationsDatabase

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

class HealthMonitor(commands.Cog):
    """Monitors system resource health and internal module status."""
    
    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    async def get_system_health(self) -> dict:
        """Collects current system health metrics."""
        cpu = 0.0
        ram_mb = 0.0
        
        if HAS_PSUTIL:
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            ram_mb = mem.used / (1024 * 1024)
        
        # Discord latency
        latency = round(self.bot.latency * 1000, 2)
        
        # Modules
        active_modules = len(self.bot.health.modules)
        
        # Real database round-trip latency
        start = time.time()
        await self.db.db.execute("SELECT 1")
        db_ping = round((time.time() - start) * 1000, 2)

        return {
            "cpu": cpu,
            "ram_mb": round(ram_mb, 2),
            "latency": latency,
            "active_modules": active_modules,
            "db_ping": db_ping
        }

    async def record_snapshot(self):
        health = await self.get_system_health()
        await self.db.save_health_snapshot(
            health["cpu"],
            health["ram_mb"],
            health["latency"],
            health["active_modules"]
        )
