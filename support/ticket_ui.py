import discord
from infrastructure.embeds import PremiumEmbed

# ── Ticket type configuration ─────────────────────────────────────────────────

TICKET_TYPES: dict[str, dict] = {
    "General Support": {
        "emoji": "🎫", "color": 0x5865F2,
        "description": "General questions, account issues, or anything that doesn't fit below.",
        "field1": ("Subject",       "Brief summary of your issue",                False),
        "field2": ("Details",       "Describe your issue in as much detail as possible.", True),
    },
    "Minecraft Support": {
        "emoji": "⛏️", "color": 0x5D8A3C,
        "description": "In-game bugs, server issues, or gameplay problems.",
        "field1": ("In-Game Name",       "Your exact Minecraft username",              False),
        "field2": ("Issue Description",  "Describe the in-game problem in full detail.", True),
    },
    "Bug Report": {
        "emoji": "🐛", "color": 0xFF9900,
        "description": "Report a bug, glitch, or technical issue with the server or bot.",
        "field1": ("Bug Title",            "Short description of the bug",                        False),
        "field2": ("Steps to Reproduce",   "How to reproduce it. Include error messages if any.", True),
    },
    "Player Report": {
        "emoji": "🚨", "color": 0xED4245,
        "description": "Report a player for violating server rules.",
        "field1": ("Player Username",  "Exact in-game or Discord name of the player",                     False),
        "field2": ("What Happened",    "Describe the incident. Include time, proof links, and witnesses.", True),
    },
    "Appeal": {
        "emoji": "⚖️", "color": 0xFEE75C,
        "description": "Appeal a moderation action such as a ban, mute, or kick.",
        "field1": ("Punishment Type",  "Ban / Mute / Kick / Warn",                                              False),
        "field2": ("Appeal Reason",    "Explain why you believe the punishment was incorrect or unjust.", True),
    },
    "Partnership": {
        "emoji": "🤝", "color": 0xEB459E,
        "description": "Apply for a server or brand partnership.",
        "field1": ("Server / Brand Name",   "Name of your server or brand",                                      False),
        "field2": ("Partnership Proposal",  "Describe your community and why you'd be a great partner.", True),
    },
    "Staff Application": {
        "emoji": "📋", "color": 0x57F287,
        "description": "Apply to join the Veyra staff team.",
        "field1": ("Applying For",      "Which role are you applying for? (e.g. Moderator, Support)",       False),
        "field2": ("Why Should We Pick You?", "Tell us about your experience and what makes you a great fit.", True),
    },
    "Other": {
        "emoji": "📌", "color": 0x99AAB5,
        "description": "Anything that doesn't fit the categories above.",
        "field1": ("Subject",   "Brief description of your request",     False),
        "field2": ("Details",   "Describe your request in full detail.", True),
    },
}


# ── Ticket creation modal ─────────────────────────────────────────────────────

class TicketModal(discord.ui.Modal):
    """Dynamic ticket creation modal — content adapts per department."""

    def __init__(self, bot, department: str):
        cfg = TICKET_TYPES.get(department, TICKET_TYPES["Other"])
        super().__init__(title=f"Open Ticket — {department}", timeout=300)
        self.bot = bot
        self.department = department

        f1_label, f1_placeholder, _ = cfg["field1"]
        f2_label, f2_placeholder, _ = cfg["field2"]

        self.field1 = discord.ui.TextInput(
            label=f1_label, placeholder=f1_placeholder,
            style=discord.TextStyle.short, required=True, max_length=100,
        )
        self.field2 = discord.ui.TextInput(
            label=f2_label, placeholder=f2_placeholder,
            style=discord.TextStyle.long, required=True, max_length=1000,
        )
        self.add_item(self.field1)
        self.add_item(self.field2)

    async def on_submit(self, interaction: discord.Interaction):
        engine = self.bot.get_cog("TicketEngine")
        if engine:
            await engine._create_ticket_from_modal(
                interaction, self.department,
                self.field1.value, self.field2.value,
            )
        else:
            await interaction.response.send_message(
                embed=PremiumEmbed.error("System Error", "Ticket engine is offline. Please try again later."),
                ephemeral=True,
            )

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        await interaction.response.send_message(
            embed=PremiumEmbed.error("Error", f"An error occurred: {error}"),
            ephemeral=True,
        )


# ── Rename modal ──────────────────────────────────────────────────────────────

class RenameTicketModal(discord.ui.Modal):
    def __init__(self, bot):
        super().__init__(title="Rename Ticket", timeout=120)
        self.bot = bot
        self.new_name = discord.ui.TextInput(
            label="New Channel Name",
            placeholder="e.g. vip-support-john (lowercase, hyphens only)",
            max_length=90, required=True,
        )
        self.add_item(self.new_name)

    async def on_submit(self, interaction: discord.Interaction):
        engine = self.bot.get_cog("TicketEngine")
        if engine:
            await engine._execute_rename(interaction, self.new_name.value)


# ── Add / Remove user modals ──────────────────────────────────────────────────

class AddUserModal(discord.ui.Modal):
    def __init__(self, bot):
        super().__init__(title="Add User to Ticket", timeout=120)
        self.bot = bot
        self.user_input = discord.ui.TextInput(
            label="User ID", placeholder="Enter the user's Discord ID (e.g. 123456789012345678)",
            max_length=30, required=True,
        )
        self.add_item(self.user_input)

    async def on_submit(self, interaction: discord.Interaction):
        engine = self.bot.get_cog("TicketEngine")
        if engine:
            await engine._execute_add_user(interaction, self.user_input.value)


class RemoveUserModal(discord.ui.Modal):
    def __init__(self, bot):
        super().__init__(title="Remove User from Ticket", timeout=120)
        self.bot = bot
        self.user_input = discord.ui.TextInput(
            label="User ID", placeholder="Enter the user's Discord ID to remove",
            max_length=30, required=True,
        )
        self.add_item(self.user_input)

    async def on_submit(self, interaction: discord.Interaction):
        engine = self.bot.get_cog("TicketEngine")
        if engine:
            await engine._execute_remove_user(interaction, self.user_input.value)


# ── Views ─────────────────────────────────────────────────────────────────────

class TicketCreateDropdown(discord.ui.Select):
    def __init__(self, bot):
        self.bot = bot
        options = [
            discord.SelectOption(
                label=name,
                description=cfg["description"][:100],
                emoji=cfg["emoji"],
            )
            for name, cfg in TICKET_TYPES.items()
        ]
        super().__init__(
            placeholder="📂  Select a department to open a ticket…",
            min_values=1, max_values=1,
            options=options,
            custom_id="veyra_ticket_create_dropdown",
        )

    async def callback(self, interaction: discord.Interaction):
        department = self.values[0]
        modal = TicketModal(self.bot, department)
        await interaction.response.send_modal(modal)


class TicketCreationView(discord.ui.View):
    """Persistent ticket panel view. Pass bot on first construction; omit for add_view registration."""

    def __init__(self, bot=None):
        super().__init__(timeout=None)
        if bot:
            self.add_item(TicketCreateDropdown(bot))
        else:
            # Lightweight registration for add_view (no bot reference needed for persistence)
            self.add_item(_StaticDropdown())


class _StaticDropdown(discord.ui.Select):
    """Stub dropdown used only for persistent view registration (custom_id must match)."""
    def __init__(self):
        options = [discord.SelectOption(label=name, emoji=cfg["emoji"]) for name, cfg in TICKET_TYPES.items()]
        super().__init__(
            placeholder="📂  Select a department to open a ticket…",
            min_values=1, max_values=1, options=options,
            custom_id="veyra_ticket_create_dropdown",
        )

    async def callback(self, interaction: discord.Interaction):
        # Handled by TicketEngine.on_interaction
        pass


class TicketControlsView(discord.ui.View):
    """Persistent controls shown inside every open ticket channel."""

    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(label="Close",       style=discord.ButtonStyle.danger,    custom_id="veyra_ticket_close",        emoji="🔒", row=0))
        self.add_item(discord.ui.Button(label="Claim",       style=discord.ButtonStyle.primary,   custom_id="veyra_ticket_claim",        emoji="🙋", row=0))
        self.add_item(discord.ui.Button(label="Transcript",  style=discord.ButtonStyle.secondary, custom_id="veyra_ticket_transcript",   emoji="📜", row=0))
        self.add_item(discord.ui.Button(label="Rename",      style=discord.ButtonStyle.secondary, custom_id="veyra_ticket_rename",       emoji="✏️", row=1))
        self.add_item(discord.ui.Button(label="Add User",    style=discord.ButtonStyle.secondary, custom_id="veyra_ticket_add_user",     emoji="➕", row=1))
        self.add_item(discord.ui.Button(label="Remove User", style=discord.ButtonStyle.secondary, custom_id="veyra_ticket_remove_user",  emoji="➖", row=1))


class TicketCloseConfirmView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(label="Confirm Close", style=discord.ButtonStyle.danger,     custom_id="veyra_ticket_confirm_close"))
        self.add_item(discord.ui.Button(label="Cancel",        style=discord.ButtonStyle.secondary,  custom_id="veyra_ticket_cancel_close"))
