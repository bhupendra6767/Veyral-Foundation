import discord
from discord.ext import commands
from release.release_ui import SetupWizardView
from infrastructure.embeds import PremiumEmbed

class SetupWizard(commands.Cog):
    """Interactive wizard to initialize server configurations."""
    def __init__(self, bot):
        self.bot = bot
        
    async def start_wizard(self, interaction: discord.Interaction):
        embed = PremiumEmbed.info("Veyra Configuration Wizard", "Click below to begin initializing your enterprise environment.")
        view = SetupWizardView()
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
