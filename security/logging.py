"""
VeyraShield Premium Security Logger — event-driven logging with premium embeds.
Covers: message delete/edit, member join/leave, role/channel/category CRUD,
voice events, mod actions, ticket/suggestion/poll events, server settings.
"""
import datetime
import discord
from discord.ext import commands

from security.database import SecurityDatabase
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")

# ── Event type constants ───────────────────────────────────────────────────────

EVT_MESSAGE_DELETE   = "message_delete"
EVT_MESSAGE_EDIT     = "message_edit"
EVT_MEMBER_JOIN      = "member_join"
EVT_MEMBER_LEAVE     = "member_leave"
EVT_MEMBER_VERIFY    = "member_verify"
EVT_ROLE_CREATE      = "role_create"
EVT_ROLE_DELETE      = "role_delete"
EVT_ROLE_EDIT        = "role_edit"
EVT_CHANNEL_CREATE   = "channel_create"
EVT_CHANNEL_DELETE   = "channel_delete"
EVT_CHANNEL_EDIT     = "channel_edit"
EVT_CATEGORY_CREATE  = "category_create"
EVT_CATEGORY_DELETE  = "category_delete"
EVT_CATEGORY_EDIT    = "category_edit"
EVT_VOICE_JOIN       = "voice_join"
EVT_VOICE_LEAVE      = "voice_leave"
EVT_VOICE_MOVE       = "voice_move"
EVT_TIMEOUT          = "timeout"
EVT_KICK             = "kick"
EVT_BAN              = "ban"
EVT_UNBAN            = "unban"
EVT_SERVER_SETTINGS  = "server_settings"
EVT_ALL              = "all"

ALL_EVENTS = [
    EVT_MESSAGE_DELETE, EVT_MESSAGE_EDIT, EVT_MEMBER_JOIN, EVT_MEMBER_LEAVE,
    EVT_MEMBER_VERIFY, EVT_ROLE_CREATE, EVT_ROLE_DELETE, EVT_ROLE_EDIT,
    EVT_CHANNEL_CREATE, EVT_CHANNEL_DELETE, EVT_CHANNEL_EDIT,
    EVT_CATEGORY_CREATE, EVT_CATEGORY_DELETE, EVT_CATEGORY_EDIT,
    EVT_VOICE_JOIN, EVT_VOICE_LEAVE, EVT_VOICE_MOVE,
    EVT_TIMEOUT, EVT_KICK, EVT_BAN, EVT_UNBAN, EVT_SERVER_SETTINGS,
]


class SecurityLogger:
    """Sends premium log embeds to configured log channels."""

    def __init__(self, db: SecurityDatabase, bot: discord.Client):
        self.db = db
        self.bot = bot

    async def _send(self, guild: discord.Guild, event_type: str, embed: discord.Embed):
        """Looks up the log channel and sends the embed. Silently fails if not configured."""
        channel_id = await self.db.get_log_channel(guild.id, event_type)
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if not channel:
            return
        try:
            await channel.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            pass

    # ── Message events ─────────────────────────────────────────────────────────

    async def log_message_delete(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return
        embed = PremiumEmbed(
            title="🗑️ Message Deleted",
            description=f"**Author:** {message.author.mention} (`{message.author.id}`)\n"
                        f"**Channel:** {message.channel.mention}\n"
                        f"**Content:**\n>>> {message.content[:1800] or '*No text content*'}",
            color=PremiumEmbed.ERROR_COLOR
        )
        embed.set_thumbnail(url=message.author.display_avatar.url)
        await self._send(message.guild, EVT_MESSAGE_DELETE, embed)

    async def log_message_edit(self, before: discord.Message, after: discord.Message):
        if not before.guild or before.author.bot:
            return
        if before.content == after.content:
            return
        embed = PremiumEmbed(
            title="✏️ Message Edited",
            description=f"**Author:** {before.author.mention} (`{before.author.id}`)\n"
                        f"**Channel:** {before.channel.mention}\n"
                        f"[Jump to Message]({after.jump_url})",
            color=PremiumEmbed.WARN_COLOR
        )
        embed.add_field(name="Before", value=before.content[:1000] or "*empty*", inline=False)
        embed.add_field(name="After",  value=after.content[:1000] or "*empty*",  inline=False)
        embed.set_thumbnail(url=before.author.display_avatar.url)
        await self._send(before.guild, EVT_MESSAGE_EDIT, embed)

    # ── Member events ──────────────────────────────────────────────────────────

    async def log_member_join(self, member: discord.Member):
        age = datetime.datetime.now(datetime.timezone.utc) - member.created_at
        age_str = f"{age.days}d {age.seconds // 3600}h"
        embed = PremiumEmbed(
            title="📥 Member Joined",
            description=f"{member.mention} (`{member.id}`)",
            color=PremiumEmbed.SUCCESS_COLOR
        )
        embed.add_field(name="Account Created", value=f"<t:{int(member.created_at.timestamp())}:R>", inline=True)
        embed.add_field(name="Account Age", value=age_str, inline=True)
        embed.add_field(name="Guild Size", value=str(member.guild.member_count), inline=True)
        embed.set_thumbnail(url=member.display_avatar.url)
        await self._send(member.guild, EVT_MEMBER_JOIN, embed)

    async def log_member_leave(self, member: discord.Member):
        joined = member.joined_at
        duration = ""
        if joined:
            delta = datetime.datetime.now(datetime.timezone.utc) - joined
            duration = f"{delta.days}d {delta.seconds // 3600}h"
        roles = [r.mention for r in member.roles if r.name != "@everyone"]
        embed = PremiumEmbed(
            title="📤 Member Left",
            description=f"{member.mention} (`{member.id}`)",
            color=PremiumEmbed.ERROR_COLOR
        )
        embed.add_field(name="Joined", value=f"<t:{int(joined.timestamp())}:R>" if joined else "Unknown", inline=True)
        embed.add_field(name="Time in Server", value=duration or "Unknown", inline=True)
        embed.add_field(name="Roles", value=", ".join(roles[:10]) or "None", inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        await self._send(member.guild, EVT_MEMBER_LEAVE, embed)

    # ── Role events ────────────────────────────────────────────────────────────

    async def log_role_create(self, role: discord.Role, executor: discord.Member = None):
        embed = PremiumEmbed(
            title="➕ Role Created",
            description=f"**Role:** {role.mention} (`{role.id}`)\n"
                        f"**Color:** `{str(role.color)}`\n"
                        f"**Mentionable:** {role.mentionable}\n"
                        f"**Hoisted:** {role.hoist}",
            color=role.color.value or PremiumEmbed.SUCCESS_COLOR
        )
        if executor:
            embed.add_field(name="Created By", value=executor.mention, inline=True)
        await self._send(role.guild, EVT_ROLE_CREATE, embed)

    async def log_role_delete(self, role: discord.Role, executor: discord.Member = None):
        embed = PremiumEmbed(
            title="🗑️ Role Deleted",
            description=f"**Role:** `{role.name}` (`{role.id}`)\n"
                        f"**Color:** `{str(role.color)}`\n"
                        f"**Members:** {len(role.members)}",
            color=PremiumEmbed.ERROR_COLOR
        )
        if executor:
            embed.add_field(name="Deleted By", value=executor.mention, inline=True)
        await self._send(role.guild, EVT_ROLE_DELETE, embed)

    async def log_role_edit(self, before: discord.Role, after: discord.Role):
        changes = []
        if before.name != after.name:
            changes.append(f"Name: `{before.name}` → `{after.name}`")
        if before.color != after.color:
            changes.append(f"Color: `{before.color}` → `{after.color}`")
        if before.permissions != after.permissions:
            changes.append("Permissions changed")
        if before.hoist != after.hoist:
            changes.append(f"Hoisted: {before.hoist} → {after.hoist}")
        if before.mentionable != after.mentionable:
            changes.append(f"Mentionable: {before.mentionable} → {after.mentionable}")
        if not changes:
            return
        embed = PremiumEmbed(
            title="✏️ Role Edited",
            description=f"**Role:** {after.mention}\n" + "\n".join(changes),
            color=PremiumEmbed.WARN_COLOR
        )
        await self._send(after.guild, EVT_ROLE_EDIT, embed)

    # ── Channel events ─────────────────────────────────────────────────────────

    async def log_channel_create(self, channel: discord.abc.GuildChannel):
        is_cat = isinstance(channel, discord.CategoryChannel)
        evt = EVT_CATEGORY_CREATE if is_cat else EVT_CHANNEL_CREATE
        title = "📁 Category Created" if is_cat else "➕ Channel Created"
        embed = PremiumEmbed(
            title=title,
            description=f"**Name:** {getattr(channel, 'mention', channel.name)}\n"
                        f"**Type:** {str(channel.type).replace('_', ' ').title()}\n"
                        f"**ID:** `{channel.id}`",
            color=PremiumEmbed.SUCCESS_COLOR
        )
        await self._send(channel.guild, evt, embed)

    async def log_channel_delete(self, channel: discord.abc.GuildChannel):
        is_cat = isinstance(channel, discord.CategoryChannel)
        evt = EVT_CATEGORY_DELETE if is_cat else EVT_CHANNEL_DELETE
        title = "📁 Category Deleted" if is_cat else "🗑️ Channel Deleted"
        embed = PremiumEmbed(
            title=title,
            description=f"**Name:** `{channel.name}`\n"
                        f"**Type:** {str(channel.type).replace('_', ' ').title()}\n"
                        f"**ID:** `{channel.id}`",
            color=PremiumEmbed.ERROR_COLOR
        )
        await self._send(channel.guild, evt, embed)

    async def log_channel_edit(self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel):
        changes = []
        if before.name != after.name:
            changes.append(f"Name: `{before.name}` → `{after.name}`")
        if hasattr(before, "topic") and before.topic != after.topic:
            changes.append(f"Topic changed")
        if hasattr(before, "slowmode_delay") and before.slowmode_delay != after.slowmode_delay:
            changes.append(f"Slowmode: `{before.slowmode_delay}s` → `{after.slowmode_delay}s`")
        if not changes:
            return
        is_cat = isinstance(after, discord.CategoryChannel)
        evt = EVT_CATEGORY_EDIT if is_cat else EVT_CHANNEL_EDIT
        embed = PremiumEmbed(
            title="✏️ Channel Edited",
            description=f"**Channel:** {getattr(after, 'mention', after.name)}\n" + "\n".join(changes),
            color=PremiumEmbed.WARN_COLOR
        )
        await self._send(after.guild, evt, embed)

    # ── Voice events ───────────────────────────────────────────────────────────

    async def log_voice_state(self, member: discord.Member,
                              before: discord.VoiceState, after: discord.VoiceState):
        if before.channel == after.channel:
            return

        if before.channel is None and after.channel is not None:
            evt, title, color = EVT_VOICE_JOIN, "🔊 Voice Joined", PremiumEmbed.SUCCESS_COLOR
            desc = f"{member.mention} joined **{after.channel.name}**"
        elif before.channel is not None and after.channel is None:
            evt, title, color = EVT_VOICE_LEAVE, "🔇 Voice Left", PremiumEmbed.ERROR_COLOR
            desc = f"{member.mention} left **{before.channel.name}**"
        else:
            evt, title, color = EVT_VOICE_MOVE, "🔀 Voice Moved", PremiumEmbed.WARN_COLOR
            desc = f"{member.mention} moved from **{before.channel.name}** → **{after.channel.name}**"

        embed = PremiumEmbed(title=title, description=desc, color=color)
        embed.set_thumbnail(url=member.display_avatar.url)
        await self._send(member.guild, evt, embed)

    # ── Mod action events ──────────────────────────────────────────────────────

    async def log_mod_action(self, guild: discord.Guild, action: str,
                              target: discord.User, moderator: discord.User,
                              reason: str, duration: str = ""):
        action_map = {
            "ban": (EVT_BAN, "🔨 Member Banned", PremiumEmbed.ERROR_COLOR),
            "unban": (EVT_UNBAN, "🔓 Member Unbanned", PremiumEmbed.SUCCESS_COLOR),
            "kick": (EVT_KICK, "👢 Member Kicked", PremiumEmbed.WARN_COLOR),
            "timeout": (EVT_TIMEOUT, "⏱️ Member Timed Out", PremiumEmbed.WARN_COLOR),
            "mute": (EVT_TIMEOUT, "🔇 Member Muted", PremiumEmbed.WARN_COLOR),
        }
        evt, title, color = action_map.get(action, (EVT_ALL, f"🛡️ {action.title()}", PremiumEmbed.BRAND_COLOR))
        desc = (f"**Target:** {target.mention} (`{target.id}`)\n"
                f"**Moderator:** {moderator.mention}\n"
                f"**Reason:** {reason}")
        if duration:
            desc += f"\n**Duration:** {duration}"
        embed = PremiumEmbed(title=title, description=desc, color=color)
        embed.set_thumbnail(url=target.display_avatar.url)
        await self._send(guild, evt, embed)

    # ── Server settings ────────────────────────────────────────────────────────

    async def log_server_update(self, before: discord.Guild, after: discord.Guild):
        changes = []
        if before.name != after.name:
            changes.append(f"Name: `{before.name}` → `{after.name}`")
        if before.icon != after.icon:
            changes.append("Server icon changed")
        if before.verification_level != after.verification_level:
            changes.append(f"Verification: `{before.verification_level}` → `{after.verification_level}`")
        if not changes:
            return
        embed = PremiumEmbed(
            title="⚙️ Server Settings Updated",
            description="\n".join(changes),
            color=PremiumEmbed.WARN_COLOR
        )
        await self._send(after, EVT_SERVER_SETTINGS, embed)

    # ── Generic event dispatcher (for external modules) ────────────────────────

    async def log_event(self, guild: discord.Guild, event_type: str,
                        title: str, description: str, color: int = PremiumEmbed.BRAND_COLOR):
        """Generic logger for ticket/poll/suggestion events from other modules."""
        embed = PremiumEmbed(title=title, description=description, color=color)
        await self._send(guild, event_type, embed)


# ── Logging cog (event listeners) ─────────────────────────────────────────────

class LoggingCog(commands.Cog):
    """Attaches Discord event listeners to the SecurityLogger."""

    def __init__(self, bot, logger: SecurityLogger, db: SecurityDatabase):
        self.bot = bot
        self.logger = logger
        self.db = db

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        await self.logger.log_message_delete(message)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        await self.logger.log_message_edit(before, after)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        await self.logger.log_member_join(member)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        await self.logger.log_member_leave(member)

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        executor = await self._get_audit_executor(role.guild, discord.AuditLogAction.role_create)
        await self.logger.log_role_create(role, executor)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        executor = await self._get_audit_executor(role.guild, discord.AuditLogAction.role_delete)
        await self.logger.log_role_delete(role, executor)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        await self.logger.log_role_edit(before, after)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel):
        await self.logger.log_channel_create(channel)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        await self.logger.log_channel_delete(channel)

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before: discord.abc.GuildChannel,
                                       after: discord.abc.GuildChannel):
        await self.logger.log_channel_edit(before, after)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member,
                                     before: discord.VoiceState, after: discord.VoiceState):
        await self.logger.log_voice_state(member, before, after)

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild):
        await self.logger.log_server_update(before, after)

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        executor = await self._get_audit_executor(guild, discord.AuditLogAction.ban)
        reason = "Unknown"
        try:
            async for entry in guild.audit_logs(limit=1, action=discord.AuditLogAction.ban):
                if entry.target.id == user.id:
                    reason = entry.reason or "No reason provided"
                    break
        except Exception:
            pass
        await self.logger.log_mod_action(guild, "ban", user, executor or self.bot.user, reason)
        await self.db.log_mod_action(guild.id, user.id, (executor.id if executor else self.bot.user.id),
                                     "ban", reason)

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        executor = await self._get_audit_executor(guild, discord.AuditLogAction.unban)
        await self.logger.log_mod_action(guild, "unban", user, executor or self.bot.user, "Unbanned")

    async def _get_audit_executor(self, guild: discord.Guild,
                                   action: discord.AuditLogAction) -> discord.Member | None:
        if not guild.me or not guild.me.guild_permissions.view_audit_log:
            return None
        try:
            async for entry in guild.audit_logs(limit=1, action=action):
                return entry.user
        except Exception:
            pass
        return None
