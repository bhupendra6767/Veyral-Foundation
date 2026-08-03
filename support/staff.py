import discord
from discord.ext import commands
from discord import app_commands
from support.ticket_database import TicketDatabase
from infrastructure.embeds import PremiumEmbed
from infrastructure.permissions import founder_only
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("support")


class StaffPerformance(commands.Cog):
    """Staff performance dashboard, statistics, leaderboard, and analytics."""

    def __init__(self, bot, db: TicketDatabase):
        self.bot = bot
        self.db = db

    staff_group = app_commands.Group(
        name="staff", description="Staff performance and analytics."
    )

    # ── /staff stats ──────────────────────────────────────────────────────────

    @staff_group.command(name="stats", description="View your personal staff performance statistics.")
    async def staff_stats(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        row = await self.db.db.fetchone(
            "SELECT tickets_claimed, tickets_closed, total_response_time, total_resolution_time, "
            "rating_sum, rating_count FROM veyra_staff_performance WHERE guild_id=? AND user_id=?",
            (interaction.guild.id, interaction.user.id)
        )

        if not row:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("No Stats", "You have no recorded staff activity yet."),
                ephemeral=True,
            )
            return

        claimed, closed, resp_time, res_time, rating_sum, rating_count = row
        avg_rating = f"{rating_sum / rating_count:.1f} ⭐" if rating_count > 0 else "No ratings yet"
        avg_resp = f"{resp_time / max(claimed, 1) / 60:.1f} min" if resp_time else "N/A"
        avg_res = f"{res_time / max(closed, 1) / 3600:.1f} hrs" if res_time else "N/A"

        embed = PremiumEmbed.analytics(
            title=f"Staff Stats – {interaction.user.display_name}",
            description="Your personal performance metrics from the support platform.",
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        embed.add_field(name="🙋 Tickets Claimed", value=str(claimed), inline=True)
        embed.add_field(name="✅ Tickets Closed", value=str(closed), inline=True)
        embed.add_field(name="⭐ Avg Rating", value=avg_rating, inline=True)
        embed.add_field(name="⏱️ Avg Response Time", value=avg_resp, inline=True)
        embed.add_field(name="🕐 Avg Resolution Time", value=avg_res, inline=True)
        embed.add_field(name="\u200b", value="\u200b", inline=True)

        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /staff leaderboard ────────────────────────────────────────────────────

    @staff_group.command(name="leaderboard", description="View the top performing staff members.")
    async def staff_leaderboard(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        rows = await self.db.db.fetchall(
            "SELECT user_id, tickets_claimed, tickets_closed, rating_sum, rating_count "
            "FROM veyra_staff_performance WHERE guild_id=? "
            "ORDER BY tickets_closed DESC LIMIT 10",
            (interaction.guild.id,)
        )

        if not rows:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("Leaderboard Empty", "No staff activity recorded yet."),
                ephemeral=True,
            )
            return

        medals = ["🥇", "🥈", "🥉"]
        embed = PremiumEmbed.analytics(
            title="🏆 Staff Leaderboard",
            description="Top performing staff ranked by tickets closed.",
        )

        for i, (user_id, claimed, closed, rating_sum, rating_count) in enumerate(rows):
            medal = medals[i] if i < 3 else f"**#{i + 1}**"
            avg_r = f"{rating_sum / rating_count:.1f}⭐" if rating_count else "—"
            embed.add_field(
                name=f"{medal} <@{user_id}>",
                value=f"Closed: **{closed}** | Claimed: **{claimed}** | Rating: {avg_r}",
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /staff dashboard ──────────────────────────────────────────────────────

    @staff_group.command(name="dashboard", description="View the full staff operations dashboard.")
    @founder_only()
    async def staff_dashboard(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        total_tickets = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=?",
            (interaction.guild.id,)
        )
        open_tickets = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND status='open'",
            (interaction.guild.id,)
        )
        closed_tickets = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_tickets WHERE guild_id=? AND status='closed'",
            (interaction.guild.id,)
        )
        staff_count = await self.db.db.fetchone(
            "SELECT COUNT(*) FROM veyra_staff_performance WHERE guild_id=?",
            (interaction.guild.id,)
        )
        avg_close = await self.db.db.fetchone(
            "SELECT AVG(closed_at - created_at) FROM veyra_tickets "
            "WHERE guild_id=? AND status='closed' AND closed_at IS NOT NULL",
            (interaction.guild.id,)
        )

        t = total_tickets[0] if total_tickets else 0
        o = open_tickets[0] if open_tickets else 0
        c = closed_tickets[0] if closed_tickets else 0
        s = staff_count[0] if staff_count else 0
        avg_hrs = f"{avg_close[0] / 3600:.1f} hrs" if avg_close and avg_close[0] else "N/A"

        embed = PremiumEmbed.analytics(
            title="🎫 Support Operations Dashboard",
            description=f"Live overview for **{interaction.guild.name}**",
        )
        embed.add_field(name="📋 Total Tickets", value=str(t), inline=True)
        embed.add_field(name="🔓 Open", value=str(o), inline=True)
        embed.add_field(name="🔒 Closed", value=str(c), inline=True)
        embed.add_field(name="👥 Active Staff", value=str(s), inline=True)
        embed.add_field(name="⏱️ Avg Close Time", value=avg_hrs, inline=True)
        embed.add_field(name="📈 Close Rate", value=f"{int(c / t * 100)}%" if t else "0%", inline=True)

        # Top performer
        top = await self.db.db.fetchone(
            "SELECT user_id, tickets_closed FROM veyra_staff_performance "
            "WHERE guild_id=? ORDER BY tickets_closed DESC LIMIT 1",
            (interaction.guild.id,)
        )
        if top:
            embed.add_field(
                name="🏆 Top Performer",
                value=f"<@{top[0]}> ({top[1]} tickets closed)",
                inline=False,
            )

        await interaction.followup.send(embed=embed, ephemeral=True)

    # ── /staff analytics ──────────────────────────────────────────────────────

    @staff_group.command(name="analytics", description="View department ticket distribution.")
    @founder_only()
    async def staff_analytics(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        rows = await self.db.db.fetchall(
            "SELECT department, COUNT(*) as cnt FROM veyra_tickets "
            "WHERE guild_id=? GROUP BY department ORDER BY cnt DESC",
            (interaction.guild.id,)
        )

        if not rows:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("No Data", "No ticket data available for analysis."),
                ephemeral=True,
            )
            return

        total = sum(r[1] for r in rows)
        embed = PremiumEmbed.analytics(
            title="📊 Ticket Analytics",
            description=f"Department breakdown — **{total}** total tickets",
        )
        for dept, count in rows:
            pct = int(count / total * 100) if total else 0
            bar = "█" * int(pct / 10) + "░" * (10 - int(pct / 10))
            embed.add_field(
                name=dept,
                value=f"`{bar}` {pct}% ({count})",
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /staff activity ────────────────────────────────────────────────────────

    @staff_group.command(name="activity", description="View recent ticket activity.")
    @founder_only()
    async def staff_activity(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        rows = await self.db.db.fetchall(
            "SELECT ticket_id, user_id, department, status, claimed_by, created_at "
            "FROM veyra_tickets WHERE guild_id=? ORDER BY created_at DESC LIMIT 8",
            (interaction.guild.id,)
        )

        if not rows:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("No Tickets", "No tickets found for this server."),
                ephemeral=True,
            )
            return

        import datetime
        embed = PremiumEmbed.info(
            title="📋 Recent Ticket Activity",
            description="Latest 8 tickets across all departments",
        )
        for ticket_id, user_id, dept, status, claimed_by, created_at in rows:
            status_icon = "🟢" if status == "open" else "🔴"
            claimed = f"by <@{claimed_by}>" if claimed_by else "Unclaimed"
            ts = datetime.datetime.fromtimestamp(created_at).strftime("%m/%d %H:%M") if created_at else "?"
            embed.add_field(
                name=f"{status_icon} #{ticket_id} — {dept}",
                value=f"<@{user_id}> | {claimed} | {ts}",
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)
