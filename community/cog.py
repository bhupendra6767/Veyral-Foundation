import discord
from discord.ext import commands
from discord import app_commands

from community.database import CommunityDatabase
from community.verification import VerificationSystem
from community.welcome import WelcomeExperience
from community.statistics import StatisticsSystem
from community.suggestions import SuggestionSystem
from community.roles import RoleAutomation
from community.polls import PollSystem
from community.birthday import BirthdaySystem
from community.automation import CommunityAutomation
from infrastructure.permissions import founder_only
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")


class CommunityCog(commands.Cog):
    """Root cog for the Community Experience Platform."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    community_group = app_commands.Group(
        name="community", description="Community Experience Platform settings."
    )

    @community_group.command(
        name="config", description="Configure community channels and settings."
    )
    @founder_only()
    async def config(
        self,
        interaction: discord.Interaction,
        welcome_channel: discord.TextChannel = None,
        goodbye_channel: discord.TextChannel = None,
        suggestion_channel: discord.TextChannel = None,
        verification_channel: discord.TextChannel = None,
        verified_role: discord.Role = None,
        birthday_channel: discord.TextChannel = None,
        birthday_role: discord.Role = None,
    ):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        updates = []

        if welcome_channel:
            await self.db.update_setting(interaction.guild.id, "welcome_channel_id", welcome_channel.id)
            updates.append(f"Welcome Channel: {welcome_channel.mention}")

        if goodbye_channel:
            await self.db.update_setting(interaction.guild.id, "goodbye_channel_id", goodbye_channel.id)
            updates.append(f"Goodbye Channel: {goodbye_channel.mention}")

        if suggestion_channel:
            await self.db.update_setting(interaction.guild.id, "suggestion_channel_id", suggestion_channel.id)
            updates.append(f"Suggestion Channel: {suggestion_channel.mention}")

        if verification_channel:
            await self.db.update_setting(interaction.guild.id, "verification_channel_id", verification_channel.id)
            updates.append(f"Verification Channel: {verification_channel.mention}")

            settings = await self.db.get_settings(interaction.guild.id)
            r_id = verified_role.id if verified_role else settings.get("verified_role_id")
            if r_id:
                ver_sys = self.bot.get_cog("VerificationSystem")
                if ver_sys:
                    await ver_sys.setup_verification_panel(verification_channel)
                    updates.append("Verification Panel Deployed")

        if verified_role:
            await self.db.update_setting(interaction.guild.id, "verified_role_id", verified_role.id)
            updates.append(f"Verified Role: {verified_role.mention}")

        if birthday_channel:
            await self.db.update_setting(interaction.guild.id, "birthday_channel_id", birthday_channel.id)
            updates.append(f"Birthday Channel: {birthday_channel.mention}")

        if birthday_role:
            await self.db.update_setting(interaction.guild.id, "birthday_role_id", birthday_role.id)
            updates.append(f"Birthday Role: {birthday_role.mention}")

        if not updates:
            await interaction.response.send_message(
                "No configuration changes were provided.", ephemeral=True
            )
            return

        embed = PremiumEmbed.success("Community Configuration Updated", "\n".join(updates))
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    """Register the Community Experience Platform and all sub-modules."""
    db = CommunityDatabase(bot.db)
    await db.init_schema()

    await bot.add_cog(CommunityCog(bot, db))
    await bot.add_cog(VerificationSystem(bot, db))
    await bot.add_cog(WelcomeExperience(bot, db))
    await bot.add_cog(StatisticsSystem(bot, db))
    await bot.add_cog(SuggestionSystem(bot, db))
    await bot.add_cog(RoleAutomation(bot, db))
    await bot.add_cog(PollSystem(bot, db))
    await bot.add_cog(BirthdaySystem(bot, db))
    await bot.add_cog(CommunityAutomation(bot, db))

    log.info("Community Experience Platform loaded (9 cogs).")
