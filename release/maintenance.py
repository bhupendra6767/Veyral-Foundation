import discord
from discord.ext import commands
from core.logger import LoggerSystem
from infrastructure.embeds import PremiumEmbed

log = LoggerSystem.get_logger("release")

class MaintenanceMode(commands.Cog):
    """Enterprise Maintenance Mode feature."""
    def __init__(self, bot):
        self.bot = bot
        self.maintenance_enabled = False
        
    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if not self.maintenance_enabled or not interaction.command:
            return

        # Guard: guild_permissions is unavailable in DMs
        if not interaction.guild:
            return

        is_admin = (
            isinstance(interaction.user, discord.Member)
            and interaction.user.guild_permissions.administrator
        )
        if is_admin:
            return

        # Only respond if the interaction has not already been acknowledged
        if interaction.response.is_done():
            return

        embed = PremiumEmbed.warning(
            "Maintenance Mode",
            "The enterprise platform is currently undergoing scheduled maintenance. Please try again later."
        )
        try:
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.InteractionResponded:
            pass  # Another handler already responded — maintenance notice is not critical
