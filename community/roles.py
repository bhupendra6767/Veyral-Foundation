import discord
from discord.ext import commands
from discord import app_commands
from community.database import CommunityDatabase
from infrastructure.embeds import PremiumEmbed
from infrastructure.permissions import founder_only
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")


class RoleAutomation(commands.Cog):
    """Advanced Role Automation Engine — button-role panels and auto-role assignment."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Assigns auto-roles to new members if configured."""
        if member.bot:
            return
        # Auto-assign the Member role if it exists
        member_role = discord.utils.get(member.guild.roles, name="👤・Member")
        if member_role:
            try:
                await member.add_roles(member_role, reason="Veyra: auto-role on join")
            except (discord.Forbidden, discord.HTTPException) as e:
                log.warning(f"RoleAutomation: could not assign Member role in {member.guild.id}: {e}")
