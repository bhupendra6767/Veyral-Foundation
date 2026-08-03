import discord
from discord.ext import commands
from discord import app_commands
from support.ticket_database import TicketDatabase
from infrastructure.embeds import PremiumEmbed
from infrastructure.permissions import founder_only

class OperationsDashboard(commands.Cog):
    """Live Operations Dashboard for Founders/Managers."""
    
    def __init__(self, bot, db: TicketDatabase):
        self.bot = bot
        self.db = db

    @app_commands.command(name="support_operations", description="View the live Support Operations Dashboard.")
    @founder_only()
    async def view_operations(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        # Fetch basic stats from DB
        tickets = await self.db.db.fetchall("SELECT status FROM veyra_tickets WHERE guild_id = ?", (interaction.guild.id,))
        
        total = len(tickets)
        open_t = sum(1 for t in tickets if t[0] == 'open')
        closed_t = sum(1 for t in tickets if t[0] == 'closed')
        
        embed = PremiumEmbed.analytics(
            title="📊 Support Operations Dashboard",
            description="Live overview of enterprise support metrics."
        )
        embed.add_field(name="Total Tickets", value=str(total), inline=True)
        embed.add_field(name="Open Tickets", value=str(open_t), inline=True)
        embed.add_field(name="Closed Tickets", value=str(closed_t), inline=True)
        
        # Add staff performance summary
        staff_perf = await self.db.db.fetchall("SELECT user_id, tickets_claimed, tickets_closed FROM veyra_staff_performance WHERE guild_id = ? ORDER BY tickets_closed DESC LIMIT 3", (interaction.guild.id,))
        
        if staff_perf:
            perf_str = ""
            for sp in staff_perf:
                perf_str += f"<@{sp[0]}> - Claimed: {sp[1]} | Closed: {sp[2]}\n"
            embed.add_field(name="Top Staff Performers", value=perf_str, inline=False)
            
        await interaction.response.send_message(embed=embed, ephemeral=True)
