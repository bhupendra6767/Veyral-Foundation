import discord
from infrastructure.embeds import PremiumEmbed


# ── Verification ──────────────────────────────────────────────────────────────

class VerificationButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Verify to Enter",
            style=discord.ButtonStyle.success,
            custom_id="veyra_verify_btn",
            emoji="✅",
        )

    async def callback(self, interaction: discord.Interaction):
        # Handled by VerificationSystem.on_interaction
        pass


class VerificationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(VerificationButton())


# ── Suggestions ───────────────────────────────────────────────────────────────

class SuggestionActionView(discord.ui.View):
    """Persistent suggestion voting + staff action view."""

    def __init__(self, suggestion_id: int, upvotes: int = 0, downvotes: int = 0):
        super().__init__(timeout=None)
        self.suggestion_id = suggestion_id

        self.add_item(discord.ui.Button(
            label=str(upvotes), emoji="👍",
            style=discord.ButtonStyle.secondary,
            custom_id=f"veyra_sug_up_{suggestion_id}",
        ))
        self.add_item(discord.ui.Button(
            label=str(downvotes), emoji="👎",
            style=discord.ButtonStyle.secondary,
            custom_id=f"veyra_sug_down_{suggestion_id}",
        ))
        self.add_item(discord.ui.Button(
            label="Accept", emoji="✅",
            style=discord.ButtonStyle.success,
            custom_id=f"veyra_sug_accept_{suggestion_id}",
        ))
        self.add_item(discord.ui.Button(
            label="Consider", emoji="🤔",
            style=discord.ButtonStyle.primary,
            custom_id=f"veyra_sug_consider_{suggestion_id}",
        ))
        self.add_item(discord.ui.Button(
            label="Deny", emoji="❌",
            style=discord.ButtonStyle.danger,
            custom_id=f"veyra_sug_deny_{suggestion_id}",
        ))


# ── Polls ─────────────────────────────────────────────────────────────────────

POLL_EMOJIS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣"]


class PollOptionButton(discord.ui.Button):
    def __init__(self, poll_id: int, option_index: int, label: str):
        super().__init__(
            label=label[:77],
            emoji=POLL_EMOJIS[option_index],
            style=discord.ButtonStyle.primary,
            custom_id=f"veyra_poll_{poll_id}_{option_index}",
        )

    async def callback(self, interaction: discord.Interaction):
        # Handled by PollSystem.on_interaction
        pass


class PollView(discord.ui.View):
    def __init__(self, poll_id: int, options: list[str]):
        super().__init__(timeout=None)
        for i, opt in enumerate(options[:4]):
            self.add_item(PollOptionButton(poll_id, i, opt))
