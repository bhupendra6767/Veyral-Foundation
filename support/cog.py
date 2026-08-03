import discord
from discord.ext import commands
from discord import app_commands

from support.ticket_database import TicketDatabase
from support.tickets import TicketEngine
from support.transcripts import TranscriptsSystem
from support.analytics import AnalyticsSystem
from support.staff import StaffPerformance
from support.operations import OperationsDashboard
from infrastructure.permissions import founder_only
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("support")


class SupportCog(commands.Cog):
    """Root cog for the Support & Operations Platform."""

    def __init__(self, bot, db: TicketDatabase):
        self.bot = bot
        self.db = db

    support_group = app_commands.Group(
        name="support", description="Support & Operations Platform settings."
    )

    @support_group.command(name="deploy", description="Deploy the enterprise ticket panel.")
    @founder_only()
    async def deploy_panel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        engine = self.bot.get_cog("TicketEngine")
        if engine:
            await engine.setup_panel(channel)
            await interaction.response.send_message(
                embed=PremiumEmbed.success("Deployed", f"Ticket panel deployed to {channel.mention}"),
                ephemeral=True,
            )
        else:
            await interaction.response.send_message("Failed to find Ticket Engine.", ephemeral=True)

    @support_group.command(name="close", description="Force close a ticket channel.")
    @founder_only()
    async def force_close(self, interaction: discord.Interaction, channel: discord.TextChannel = None):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        target = channel or interaction.channel
        engine = self.bot.get_cog("TicketEngine")
        if not engine:
            await interaction.response.send_message("Ticket Engine offline.", ephemeral=True)
            return
        ticket = await self.db.get_ticket(target.id)
        if not ticket:
            await interaction.response.send_message("That channel is not a ticket.", ephemeral=True)
            return
        import time
        await interaction.response.send_message(f"Force closing {target.mention}...", ephemeral=True)
        try:
            await target.delete(reason=f"Force closed by {interaction.user}")
            await self.db.update_ticket_status(ticket[0], "closed", time.time())
        except Exception as e:
            await interaction.followup.send(f"Failed to close: {e}", ephemeral=True)

    @support_group.command(name="reopen", description="Reopen a closed ticket by ID.")
    @founder_only()
    async def reopen_ticket(self, interaction: discord.Interaction, ticket_id: int):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        row = await self.db.db.fetchone(
            "SELECT * FROM veyra_tickets WHERE ticket_id=? AND guild_id=?",
            (ticket_id, interaction.guild.id)
        )
        if not row:
            await interaction.response.send_message("Ticket not found.", ephemeral=True)
            return
        if row[5] != "closed":
            await interaction.response.send_message("That ticket is not closed.", ephemeral=True)
            return
        await self.db.update_ticket_status(ticket_id, "open")
        await interaction.response.send_message(
            embed=PremiumEmbed.success("Ticket Reopened", f"Ticket #{ticket_id} has been marked as open.\nNote: the original channel was deleted. Create a new one or contact the user directly."),
            ephemeral=True,
        )


async def setup(bot):
    """Register the Support & Operations Platform and all sub-modules."""
    db = TicketDatabase(bot.db)
    await db.init_schema()

    await bot.add_cog(SupportCog(bot, db))
    await bot.add_cog(TicketEngine(bot, db))
    await bot.add_cog(TranscriptsSystem(bot, db))
    await bot.add_cog(AnalyticsSystem(bot, db))
    await bot.add_cog(StaffPerformance(bot, db))
    await bot.add_cog(OperationsDashboard(bot, db))

    log.info("Support & Operations Platform loaded (6 cogs).")
