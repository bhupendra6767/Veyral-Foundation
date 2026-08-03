import discord

class ConfirmButton(discord.ui.Button):
    def __init__(self, label: str = "Confirm", style=discord.ButtonStyle.success, **kwargs):
        super().__init__(label=label, style=style, **kwargs)

    async def callback(self, interaction: discord.Interaction):
        self.view.value = True
        self.view.stop()
        await interaction.response.defer()

class CancelButton(discord.ui.Button):
    def __init__(self, label: str = "Cancel", style=discord.ButtonStyle.secondary, **kwargs):
        super().__init__(label=label, style=style, **kwargs)

    async def callback(self, interaction: discord.Interaction):
        self.view.value = False
        self.view.stop()
        await interaction.response.defer()

class ConfirmView(discord.ui.View):
    """A standard confirmation dialog view."""
    def __init__(self, timeout: float = 60.0):
        super().__init__(timeout=timeout)
        self.value = None
        self.add_item(ConfirmButton())
        self.add_item(CancelButton())
        
class UIManager:
    """Manages creation and handling of premium UI components."""
    
    @staticmethod
    async def prompt_confirmation(interaction: discord.Interaction, embed: discord.Embed) -> bool:
        """Sends a confirmation prompt and waits for the user's response."""
        view = ConfirmView()
        if interaction.response.is_done():
            msg = await interaction.followup.send(embed=embed, view=view, ephemeral=True, wait=True)
        else:
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
            msg = await interaction.original_response()
            
        await view.wait()
        
        # Cleanup
        for child in view.children:
            child.disabled = True
        await msg.edit(view=view)
        
        return bool(view.value)
