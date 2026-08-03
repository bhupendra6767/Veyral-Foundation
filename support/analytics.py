import datetime
import discord
from discord.ext import commands
from discord import app_commands
from support.ticket_database import TicketDatabase
from infrastructure.embeds import PremiumEmbed
from infrastructure.permissions import founder_only
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("support")


class AnalyticsSystem(commands.Cog):
    """Real-time ticket metrics and performance analytics."""

    def __init__(self, bot, db: TicketDatabase):
        self.bot = bot
        self.db = db

    analytics_group = app_commands.Group(
        name="analytics", description="Real-time support analytics."
    )

    @analytics_group.command(name="overview", description="View a complete support analytics overview.")
    @founder_only()
    async def analytics_overview(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        guild_id = interaction.guild.id

        # Ticket totals
        total = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=?", (guild_id,)
        )
        open_c = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND status='open'", (guild_id,)
        )
        closed_c = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND status='closed'", (guild_id,)
        )

        # Tickets opened in last 7 days
        week_ago = (datetime.datetime.now() - datetime.timedelta(days=7)).timestamp()
        recent = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND created_at > ?",
            (guild_id, week_ago)
        )

        # Average response time (claimed_at - created_at)
        avg_claim = await self.db.db.fetchone(
            "SELECT AVG(claimed_at - created_at) FROM veyra_tickets "
            "WHERE guild_id=? AND claimed_at IS NOT NULL AND claimed_at > 0",
            (guild_id,)
        )
        avg_close = await self.db.db.fetchone(
            "SELECT AVG(closed_at - created_at) FROM veyra_tickets "
            "WHERE guild_id=? AND status='closed' AND closed_at IS NOT NULL",
            (guild_id,)
        )

        # Department breakdown
        depts = await self.db.db.fetchall(
            "SELECT department, COUNT(*) FROM veyra_tickets WHERE guild_id=? GROUP BY department ORDER BY 2 DESC LIMIT 4",
            (guild_id,)
        )

        t = total[0] if total else 0
        o = open_c[0] if open_c else 0
        c = closed_c[0] if closed_c else 0
        r = recent[0] if recent else 0
        avg_claim_str = f"{avg_claim[0] / 60:.1f} min" if avg_claim and avg_claim[0] else "N/A"
        avg_close_str = f"{avg_close[0] / 3600:.1f} hrs" if avg_close and avg_close[0] else "N/A"

        embed = PremiumEmbed.analytics(
            title="📊 Support Analytics Overview",
            description=f"Comprehensive metrics for **{interaction.guild.name}**",
        )
        embed.add_field(name="📋 Total Tickets", value=str(t), inline=True)
        embed.add_field(name="🟢 Open", value=str(o), inline=True)
        embed.add_field(name="🔴 Closed", value=str(c), inline=True)
        embed.add_field(name="📅 Last 7 Days", value=str(r), inline=True)
        embed.add_field(name="⚡ Avg First Response", value=avg_claim_str, inline=True)
        embed.add_field(name="✅ Avg Resolution", value=avg_close_str, inline=True)

        if depts:
            dept_text = "\n".join(
                f"**{d[0]}**: {d[1]} tickets ({int(d[1] / max(t, 1) * 100)}%)"
                for d in depts
            )
            embed.add_field(name="🗂️ Top Departments", value=dept_text, inline=False)

        await interaction.followup.send(embed=embed, ephemeral=True)

    @analytics_group.command(name="trends", description="View ticket volume trends by day.")
    @founder_only()
    async def analytics_trends(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        guild_id = interaction.guild.id
        rows = []
        now = datetime.datetime.now()

        for days_back in range(6, -1, -1):
            day = now - datetime.timedelta(days=days_back)
            day_start = datetime.datetime(day.year, day.month, day.day).timestamp()
            day_end = day_start + 86400
            row = await self.db.db.fetchone(
                "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND created_at >= ? AND created_at < ?",
                (guild_id, day_start, day_end)
            )
            rows.append((day.strftime("%a"), row[0] if row else 0))

        max_count = max(r[1] for r in rows) or 1
        bar_len = 14

        embed = PremiumEmbed.analytics(
            title="📈 7-Day Ticket Trends",
            description="Ticket volume for the last 7 days",
        )
        trend_lines = []
        for label, count in rows:
            filled = int(count / max_count * bar_len)
            bar = "█" * filled + "░" * (bar_len - filled)
            trend_lines.append(f"`{label}` `{bar}` **{count}**")

        embed.description += "\n\n" + "\n".join(trend_lines)
        await interaction.response.send_message(embed=embed, ephemeral=True)
