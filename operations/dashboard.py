import discord
from discord.ext import commands
from operations.ops_database import OperationsDatabase
from operations.ops_ui import OpsDashboardEmbed
from infrastructure.embeds import PremiumEmbed

class DashboardSystem(commands.Cog):
    """Core logic for rendering the operations dashboard."""
    
    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    async def render_dashboard(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        # Gather data from all modules
        health_cog = self.bot.get_cog("HealthMonitor")
        diag_cog = self.bot.get_cog("DiagnosticsSystem")
        sec_cog = self.bot.get_cog("SecurityCog")
        # OperationsDashboard is the support operations cog (support/operations.py)
        support_cog = self.bot.get_cog("OperationsDashboard")

        health_data = await health_cog.get_system_health() if health_cog else {}
        diag_data = await diag_cog.run_diagnostics(interaction.guild) if diag_cog else {"errors": []}

        score = 100
        if sec_cog:
            try:
                score = await sec_cog.db.get_security_score(interaction.guild.id)
            except Exception:
                score = 100

        tickets = {"open": 0, "closed": 0, "total": 0}
        if support_cog and hasattr(support_cog, 'db'):
            try:
                t_data = await support_cog.db.db.fetchall(
                    "SELECT status FROM veyra_tickets WHERE guild_id = ?",
                    (interaction.guild.id,)
                )
                tickets["total"] = len(t_data)
                tickets["open"] = sum(1 for t in t_data if t[0] == 'open')
                tickets["closed"] = sum(1 for t in t_data if t[0] == 'closed')
            except Exception:
                pass

        embed = OpsDashboardEmbed.create(interaction.guild, health_data, score, tickets, diag_data)
        await interaction.response.send_message(embed=embed, ephemeral=True)
