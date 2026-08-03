"""
VeyraShield Event Listeners — feeds guild events into the Shield anti-nuke engine
and the Anti-Raid engine for real-time threat detection.
"""
import discord
from discord.ext import commands

from security.shield import VeyraShield
from security.raid import AntiRaidEngine
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")


class SecurityEvents(commands.Cog):
    """Listens to guild events and routes them through VeyraShield + AntiRaidEngine."""

    def __init__(self, bot, shield: VeyraShield, raid: AntiRaidEngine):
        self.bot = bot
        self.shield = shield
        self.raid = raid

    # ── Message events ─────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Routes messages to the AutoMod engine (attached via bot attribute)."""
        if message.author.bot or not message.guild:
            return
        automod = getattr(self.bot, "automod_engine", None)
        if not automod:
            return
        result = await automod.check_message(message)
        if result:
            protection, action, reason = result
            settings = await automod.db.get_automod_settings(message.guild.id)
            await automod.execute_action(message, protection, action, reason, settings)

            # Dispatch log event
            sec_logger = getattr(self.bot, "security_logger", None)
            if sec_logger:
                from infrastructure.embeds import PremiumEmbed
                await sec_logger.log_event(
                    message.guild, "automod",
                    f"🤖 AutoMod — {protection.replace('_', ' ').title()}",
                    f"**User:** {message.author.mention}\n**Action:** `{action}`\n**Reason:** {reason}",
                    color=PremiumEmbed.WARN_COLOR
                )

    # ── Member join ────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Triggers anti-raid join analysis."""
        await self.raid.on_member_join(member)
        # Also check mass-join via shield (existing anti-nuke)
        await self.shield.check_action(
            member.guild, member, "mass_join", member.id, limit=10, window=10
        )

    # ── Anti-nuke: channel events ──────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        guild = channel.guild
        if not guild.me or not guild.me.guild_permissions.view_audit_log:
            return
        try:
            async for entry in guild.audit_logs(limit=3, action=discord.AuditLogAction.channel_delete):
                if entry.target and entry.target.id == channel.id:
                    await self.shield.check_action(
                        guild, entry.user, "channel_delete", channel.id, limit=3, window=15
                    )
                    break
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel):
        guild = channel.guild
        if not guild.me or not guild.me.guild_permissions.view_audit_log:
            return
        try:
            async for entry in guild.audit_logs(limit=3, action=discord.AuditLogAction.channel_create):
                if entry.target and entry.target.id == channel.id:
                    await self.shield.check_action(
                        guild, entry.user, "channel_create", channel.id, limit=5, window=15
                    )
                    break
        except Exception:
            pass

    # ── Anti-nuke: role events ─────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        guild = role.guild
        if not guild.me or not guild.me.guild_permissions.view_audit_log:
            return
        try:
            async for entry in guild.audit_logs(limit=3, action=discord.AuditLogAction.role_delete):
                if entry.target and entry.target.id == role.id:
                    await self.shield.check_action(
                        guild, entry.user, "role_delete", role.id, limit=3, window=15
                    )
                    break
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        guild = role.guild
        if not guild.me or not guild.me.guild_permissions.view_audit_log:
            return
        try:
            async for entry in guild.audit_logs(limit=3, action=discord.AuditLogAction.role_create):
                if entry.target and entry.target.id == role.id:
                    await self.shield.check_action(
                        guild, entry.user, "role_create", role.id, limit=5, window=15
                    )
                    break
        except Exception:
            pass

    # ── Anti-nuke: ban events ──────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User | discord.Member):
        if not guild.me or not guild.me.guild_permissions.view_audit_log:
            return
        try:
            async for entry in guild.audit_logs(limit=3, action=discord.AuditLogAction.ban):
                if entry.target and entry.target.id == user.id:
                    if entry.user and entry.user.id != self.bot.user.id:
                        await self.shield.check_action(
                            guild, entry.user, "mass_ban", user.id, limit=3, window=15
                        )
                    break
        except Exception:
            pass

    # ── Anti-nuke: webhook events ──────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel: discord.TextChannel):
        guild = channel.guild
        if not guild.me or not guild.me.guild_permissions.view_audit_log:
            return
        try:
            async for entry in guild.audit_logs(limit=3, action=discord.AuditLogAction.webhook_create):
                await self.shield.check_action(
                    guild, entry.user, "webhook_create", channel.id, limit=3, window=30
                )
                break
        except Exception:
            pass
