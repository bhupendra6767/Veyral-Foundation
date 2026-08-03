from discord.ext import commands

from release.setup_wizard import SetupWizard
from release.dashboard import UnifiedDashboard
from release.maintenance import MaintenanceMode
from release.diagnostics import ReleaseDiagnostics
from release.release import ReleaseCommands
from release.backup import BackupSystem
from release.restore import RestoreSystem
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("release")


class ReleaseCog(commands.Cog):
    """Root cog for the Release Integration module.

    Owns BackupSystem and RestoreSystem.
    Child cogs are registered directly in ``setup()`` to avoid nested
    ``add_cog()`` calls and ensure clean extension load/unload lifecycle.
    """

    def __init__(self, bot, backup_sys: BackupSystem, restore_sys: RestoreSystem):
        self.bot = bot
        self.backup_sys = backup_sys
        self.restore_sys = restore_sys


async def setup(bot):
    """Register the Release Integration module and all sub-modules."""
    backup_sys = BackupSystem(bot.db)
    restore_sys = RestoreSystem(bot.db)

    await bot.add_cog(ReleaseCog(bot, backup_sys, restore_sys))
    await bot.add_cog(SetupWizard(bot))
    await bot.add_cog(UnifiedDashboard(bot))
    await bot.add_cog(MaintenanceMode(bot))
    await bot.add_cog(ReleaseDiagnostics(bot))
    await bot.add_cog(ReleaseCommands(bot))

    log.info("Release Integration Module loaded (6 cogs).")
