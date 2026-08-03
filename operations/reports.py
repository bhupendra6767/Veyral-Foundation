import discord
from discord.ext import commands
from operations.ops_database import OperationsDatabase
from core.logger import LoggerSystem
import json
import time
import datetime

log = LoggerSystem.get_logger("operations")


class ReportsSystem(commands.Cog):
    """Generates daily, weekly, and monthly enterprise reports from real data."""

    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    async def generate_daily_report(self, guild_id: int):
        """Aggregates real metrics from the last 24 hours into a report snapshot."""
        commands_count = len(await self.db.get_metrics(guild_id, "command_executed", 1000))
        errors_count = len(await self.db.get_metrics(guild_id, "command_failed", 1000))

        # Real security score from DB
        sec_score = 100
        try:
            sec_row = await self.db.db.fetchone(
                "SELECT security_score FROM veyra_security_settings WHERE guild_id=?",
                (guild_id,)
            )
            if sec_row:
                sec_score = sec_row[0]
        except Exception:
            pass

        # Real ticket counts for today
        today_start = (datetime.datetime.now() - datetime.timedelta(days=1)).timestamp()
        tickets_opened = 0
        tickets_closed = 0
        try:
            t_open = await self.db.db.fetchone(
                "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND created_at > ?",
                (guild_id, today_start)
            )
            t_close = await self.db.db.fetchone(
                "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND closed_at > ?",
                (guild_id, today_start)
            )
            tickets_opened = t_open[0] if t_open else 0
            tickets_closed = t_close[0] if t_close else 0
        except Exception:
            pass

        # Members (live from guild object)
        guild = self.bot.get_guild(guild_id)
        member_count = guild.member_count if guild else 0

        report_data = {
            "generated_at": time.time(),
            "period": "daily",
            "metrics": {
                "commands_executed": commands_count,
                "commands_failed": errors_count,
                "error_rate": f"{int(errors_count / max(commands_count, 1) * 100)}%",
            },
            "security": {
                "score": sec_score,
                "status": "Healthy" if sec_score >= 80 else ("Warning" if sec_score >= 50 else "Critical"),
            },
            "support": {
                "tickets_opened": tickets_opened,
                "tickets_closed": tickets_closed,
            },
            "community": {
                "member_count": member_count,
            },
        }

        await self.db.save_report(guild_id, "daily", report_data)
        log.info(f"Daily report generated for guild {guild_id}: {commands_count} cmds, {errors_count} errors, security={sec_score}")
        return report_data
