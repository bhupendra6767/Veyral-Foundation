import discord
from discord.ext import commands
from discord import app_commands
from infrastructure.permissions import founder_only
from infrastructure.embeds import PremiumEmbed
from release.changelog import ReleaseChangelog

class ReleaseCommands(commands.Cog):
    """Release Candidate Commands for Founders."""
    def __init__(self, bot):
        self.bot = bot

    release_group = app_commands.Group(name="release", description="Final Integration & Release commands.")

    @release_group.command(name="info", description="View release version and notes.")
    async def view_info(self, interaction: discord.Interaction):
        embed = PremiumEmbed.info("Veyra Enterprise Release Info", f"Version: {ReleaseChangelog.VERSION}")
        notes = "\n".join([f"• {note}" for note in ReleaseChangelog.NOTES])
        embed.add_field(name="Release Notes", value=notes, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @release_group.command(name="dashboard", description="View the unified enterprise dashboard.")
    @founder_only()
    async def view_dash(self, interaction: discord.Interaction):
        dash_cog = self.bot.get_cog("UnifiedDashboard")
        if dash_cog:
            await dash_cog.render(interaction)
        else:
            await interaction.response.send_message("Dashboard offline.", ephemeral=True)

    @release_group.command(name="validate", description="Run the deployment readiness validator.")
    @founder_only()
    async def run_validate(self, interaction: discord.Interaction):
        from release.validator import DeploymentValidator
        results = await DeploymentValidator.validate_all(self.bot)
        
        if results["valid"]:
            embed = PremiumEmbed.success("Deployment Validated", "All subsystems integrated perfectly. Veyra is ready for production.")
        else:
            embed = PremiumEmbed.error("Validation Failed", "Missing dependencies detected.")
            embed.add_field(name="Errors", value="\n".join(results["errors"]))
            
        await interaction.response.send_message(embed=embed, ephemeral=True)
