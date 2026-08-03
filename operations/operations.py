import discord
from discord.ext import commands
from discord import app_commands
from operations.ops_database import OperationsDatabase
from infrastructure.permissions import founder_only
from infrastructure.embeds import PremiumEmbed

class OperationsCommands(commands.Cog):
    """Operations Intelligence & Founder Command Center Commands."""
    
    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    ops_group = app_commands.Group(name="operations", description="Enterprise Operations Intelligence commands.")
    sys_group = app_commands.Group(name="system", description="Core system health and metrics.")

    @ops_group.command(name="dashboard", description="View the centralized operations dashboard.")
    @founder_only()
    async def view_dashboard(self, interaction: discord.Interaction):
        dash_cog = self.bot.get_cog("DashboardSystem")
        if dash_cog:
            await dash_cog.render_dashboard(interaction)
        else:
            await interaction.response.send_message("Dashboard system offline.", ephemeral=True)

    @ops_group.command(name="recommendations", description="View intelligent system recommendations.")
    @founder_only()
    async def view_recommendations(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        recs = await self.db.get_recommendations(interaction.guild.id)
        if not recs:
            await interaction.response.send_message(embed=PremiumEmbed.success("All Clear", "No pending recommendations. System is optimized."), ephemeral=True)
            return
            
        embed = PremiumEmbed.info("Intelligence Recommendations", "Data-driven insights to optimize your enterprise.")
        for r in recs:
            rec_id, text, prio, _ = r
            emoji = "🔴" if prio == "High" else "🟡"
            embed.add_field(name=f"{emoji} Priority: {prio} (ID: {rec_id})", value=text, inline=False)
            
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @ops_group.command(name="diagnostics", description="Run system-wide diagnostics.")
    @founder_only()
    async def run_diagnostics(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        diag_cog = self.bot.get_cog("DiagnosticsSystem")
        if not diag_cog:
            await interaction.response.send_message("Diagnostics system offline.", ephemeral=True)
            return

        await interaction.response.send_message("Running enterprise diagnostics... please wait.", ephemeral=True)
        results = await diag_cog.run_diagnostics(interaction.guild)
        
        if not results["errors"]:
            await interaction.edit_original_response(content=None, embed=PremiumEmbed.success("Diagnostics Passed", "All subsystems are configured correctly and healthy."))
        else:
            embed = PremiumEmbed.error("Diagnostics Failed", "One or more subsystems reported configuration errors.")
            err_text = "\n".join([f"• {e}" for e in results["errors"]])
            embed.add_field(name="Errors Detected", value=err_text)
            await interaction.edit_original_response(content=None, embed=embed)

    @sys_group.command(name="health", description="View raw system resource metrics.")
    @founder_only()
    async def view_health(self, interaction: discord.Interaction):
        health_cog = self.bot.get_cog("HealthMonitor")
        if not health_cog:
            await interaction.response.send_message("Health monitor offline.", ephemeral=True)
            return
            
        data = await health_cog.get_system_health()
        
        embed = PremiumEmbed.analytics("System Resources", "Live DisCloud hardware metrics.")
        embed.add_field(name="CPU Usage", value=f"{data['cpu']}%", inline=True)
        embed.add_field(name="RAM Usage", value=f"{data['ram_mb']} MB", inline=True)
        embed.add_field(name="Gateway Latency", value=f"{data['latency']} ms", inline=True)
        embed.add_field(name="Database Ping", value=f"{data['db_ping']} ms", inline=True)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
