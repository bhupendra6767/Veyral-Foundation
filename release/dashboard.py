import discord
from discord.ext import commands
from release.release_ui import UnifiedDashboardEmbed

class UnifiedDashboard(commands.Cog):
    """Generates the unified enterprise dashboard view."""
    def __init__(self, bot):
        self.bot = bot
        
    async def render(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        health_cog = self.bot.get_cog("HealthMonitor")
        sys_health = await health_cog.get_system_health() if health_cog else {}

        bot_stats = {
            "latency": round(self.bot.latency * 1000, 2)
        }

        embed = UnifiedDashboardEmbed.create(interaction.guild, sys_health, bot_stats)
        if not interaction.response.is_done():
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.followup.send(embed=embed, ephemeral=True)
