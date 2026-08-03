"""
Veyra Enterprise Moderation — full suite of moderation slash commands.
/warn /warnings /clearwarnings /mute /unmute /timeout /untimeout
/kick /ban /unban /softban /purge /slowmode /nickname /lock /unlock /role /history
"""
import datetime
import discord
from discord.ext import commands
from discord import app_commands

from security.database import SecurityDatabase
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")

# ── Duration parser ────────────────────────────────────────────────────────────

def parse_duration(text: str) -> int:
    """Parses '10m', '2h', '1d', '30s' etc. Returns seconds. Returns 0 on failure."""
    import re
    text = text.strip().lower()
    pattern = re.compile(r'^(\d+)\s*([smhd])$')
    m = pattern.match(text)
    if not m:
        try:
            return int(text)
        except ValueError:
            return 0
    value, unit = int(m.group(1)), m.group(2)
    multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return value * multipliers.get(unit, 1)

def format_duration(seconds: int) -> str:
    if seconds <= 0:
        return "Permanent"
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


# ── Hierarchy guard ────────────────────────────────────────────────────────────

def check_hierarchy(actor: discord.Member, target: discord.Member,
                    bot_member: discord.Member) -> str | None:
    """Returns an error string if the action is disallowed, else None."""
    if target.id == actor.id:
        return "You cannot perform this action on yourself."
    if target.bot:
        return "You cannot perform moderation actions on bots."
    if target.id == target.guild.owner_id:
        return "You cannot perform this action on the server owner."
    if target.top_role >= actor.top_role:
        return "You cannot moderate someone with an equal or higher role."
    if target.top_role >= bot_member.top_role:
        return "I cannot moderate someone with a role equal to or higher than mine."
    return None


# ── ModerationCog ──────────────────────────────────────────────────────────────

class ModerationCog(commands.Cog):
    """Full moderation command suite."""

    def __init__(self, bot, db: SecurityDatabase):
        self.bot = bot
        self.db = db

    mod = app_commands.Group(
        name="mod",
        description="Moderation commands.",
        default_permissions=discord.Permissions(moderate_members=True)
    )

    # ── Helper ─────────────────────────────────────────────────────────────────

    async def _deny(self, interaction: discord.Interaction, msg: str):
        await interaction.response.send_message(
            embed=PremiumEmbed.error("Action Denied", msg), ephemeral=True
        )

    async def _resolve_member(self, interaction: discord.Interaction,
                              target: discord.Member) -> discord.Member | None:
        err = check_hierarchy(interaction.user, target, interaction.guild.me)
        if err:
            await self._deny(interaction, err)
            return None
        return target

    async def _log_and_respond(self, interaction: discord.Interaction,
                               action: str, target: discord.User | discord.Member,
                               reason: str, duration_seconds: int = 0, extra: str = ""):
        await self.db.log_mod_action(
            interaction.guild.id, target.id, interaction.user.id,
            action, reason, duration_seconds
        )
        dur = f"\n**Duration:** {format_duration(duration_seconds)}" if duration_seconds else ""
        embed = PremiumEmbed.success(
            f"✅ {action.title()}",
            f"**User:** {target.mention} (`{target.id}`)\n"
            f"**Reason:** {reason}{dur}{extra}\n"
            f"**Moderator:** {interaction.user.mention}"
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /mod warn ──────────────────────────────────────────────────────────────

    @mod.command(name="warn", description="Issue a warning to a member.")
    @app_commands.describe(member="Member to warn", reason="Reason for the warning")
    async def mod_warn(self, interaction: discord.Interaction,
                       member: discord.Member, reason: str = "No reason provided"):
        if not await self._resolve_member(interaction, member):
            return
        count = await self.db.get_warning_count(interaction.guild.id, member.id)
        warn_id = await self.db.add_warning(
            interaction.guild.id, member.id, interaction.user.id, reason
        )
        try:
            await member.send(
                embed=PremiumEmbed.warning(
                    f"⚠️ Warning — {interaction.guild.name}",
                    f"**Reason:** {reason}\n**Total Warnings:** {count + 1}"
                )
            )
        except discord.Forbidden:
            pass
        await self._log_and_respond(interaction, "warn", member, reason,
                                    extra=f"\n**Warning #{warn_id}** | Total: {count + 1}")

    # ── /mod warnings ──────────────────────────────────────────────────────────

    @mod.command(name="warnings", description="View warnings for a member.")
    @app_commands.describe(member="Member to check")
    async def mod_warnings(self, interaction: discord.Interaction, member: discord.Member):
        warns = await self.db.get_warnings(interaction.guild.id, member.id)
        if not warns:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("No Warnings", f"{member.mention} has no warnings."),
                ephemeral=True
            )
            return
        lines = []
        for warn_id, mod_id, reason, ts in warns[:10]:
            import time as _t
            dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc)
            lines.append(f"`#{warn_id}` — {reason} — <@{mod_id}> • <t:{int(ts)}:R>")
        embed = PremiumEmbed.warning(
            f"Warnings — {member.display_name}",
            "\n".join(lines)
        )
        embed.add_field(name="Total", value=str(len(warns)), inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /mod clearwarnings ─────────────────────────────────────────────────────

    @mod.command(name="clearwarnings", description="Clear all warnings for a member.")
    @app_commands.describe(member="Member to clear warnings for")
    async def mod_clearwarnings(self, interaction: discord.Interaction, member: discord.Member):
        count = await self.db.clear_warnings(interaction.guild.id, member.id)
        await self.db.log_mod_action(interaction.guild.id, member.id, interaction.user.id,
                                     "clearwarnings", f"Cleared {count} warnings")
        await interaction.response.send_message(
            embed=PremiumEmbed.success("Warnings Cleared",
                                       f"Cleared **{count}** warning(s) for {member.mention}."),
            ephemeral=True
        )

    # ── /mod timeout ───────────────────────────────────────────────────────────

    @mod.command(name="timeout", description="Timeout a member.")
    @app_commands.describe(member="Member to timeout", duration="Duration (e.g. 10m, 2h, 1d)",
                           reason="Reason")
    async def mod_timeout(self, interaction: discord.Interaction, member: discord.Member,
                          duration: str = "10m", reason: str = "No reason provided"):
        if not await self._resolve_member(interaction, member):
            return
        secs = parse_duration(duration)
        if secs <= 0 or secs > 86400 * 28:
            await self._deny(interaction, "Duration must be between 1 second and 28 days.")
            return
        try:
            until = discord.utils.utcnow() + datetime.timedelta(seconds=secs)
            await member.edit(timed_out_until=until, reason=f"[{interaction.user}] {reason}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to timeout this member.")
            return
        except discord.HTTPException as e:
            await self._deny(interaction, f"Failed to timeout: {e}")
            return
        await self._log_and_respond(interaction, "timeout", member, reason, secs)

    # ── /mod untimeout ─────────────────────────────────────────────────────────

    @mod.command(name="untimeout", description="Remove a timeout from a member.")
    @app_commands.describe(member="Member to untimeout", reason="Reason")
    async def mod_untimeout(self, interaction: discord.Interaction, member: discord.Member,
                            reason: str = "No reason provided"):
        if not await self._resolve_member(interaction, member):
            return
        try:
            await member.edit(timed_out_until=None, reason=f"[{interaction.user}] {reason}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to modify this member.")
            return
        await self._log_and_respond(interaction, "untimeout", member, reason)

    # ── /mod mute ──────────────────────────────────────────────────────────────

    @mod.command(name="mute", description="Mute a member (timeout-based).")
    @app_commands.describe(member="Member to mute", duration="Duration (e.g. 30m)", reason="Reason")
    async def mod_mute(self, interaction: discord.Interaction, member: discord.Member,
                       duration: str = "10m", reason: str = "No reason provided"):
        if not await self._resolve_member(interaction, member):
            return
        secs = parse_duration(duration)
        if secs <= 0:
            secs = 600
        try:
            until = discord.utils.utcnow() + datetime.timedelta(seconds=secs)
            await member.edit(timed_out_until=until, reason=f"[{interaction.user}] Mute: {reason}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to mute this member.")
            return
        await self._log_and_respond(interaction, "mute", member, reason, secs)

    # ── /mod unmute ────────────────────────────────────────────────────────────

    @mod.command(name="unmute", description="Unmute a member.")
    @app_commands.describe(member="Member to unmute", reason="Reason")
    async def mod_unmute(self, interaction: discord.Interaction, member: discord.Member,
                         reason: str = "No reason provided"):
        if not await self._resolve_member(interaction, member):
            return
        try:
            await member.edit(timed_out_until=None, reason=f"[{interaction.user}] Unmute: {reason}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to unmute this member.")
            return
        await self._log_and_respond(interaction, "unmute", member, reason)

    # ── /mod kick ──────────────────────────────────────────────────────────────

    @mod.command(name="kick", description="Kick a member from the server.")
    @app_commands.describe(member="Member to kick", reason="Reason")
    async def mod_kick(self, interaction: discord.Interaction, member: discord.Member,
                       reason: str = "No reason provided"):
        if not await self._resolve_member(interaction, member):
            return
        try:
            await member.send(
                embed=PremiumEmbed.error(f"Kicked — {interaction.guild.name}", f"**Reason:** {reason}")
            )
        except discord.Forbidden:
            pass
        try:
            await member.kick(reason=f"[{interaction.user}] {reason}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to kick this member.")
            return
        await self._log_and_respond(interaction, "kick", member, reason)

    # ── /mod ban ───────────────────────────────────────────────────────────────

    @mod.command(name="ban", description="Ban a member from the server.")
    @app_commands.describe(member="Member to ban", reason="Reason",
                           delete_days="Days of messages to delete (0-7)")
    async def mod_ban(self, interaction: discord.Interaction, member: discord.Member,
                      reason: str = "No reason provided", delete_days: int = 1):
        if not await self._resolve_member(interaction, member):
            return
        delete_days = max(0, min(7, delete_days))
        try:
            await member.send(
                embed=PremiumEmbed.error(f"Banned — {interaction.guild.name}", f"**Reason:** {reason}")
            )
        except discord.Forbidden:
            pass
        try:
            await interaction.guild.ban(member, reason=f"[{interaction.user}] {reason}",
                                        delete_message_days=delete_days)
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to ban this member.")
            return
        await self._log_and_respond(interaction, "ban", member, reason)

    # ── /mod unban ─────────────────────────────────────────────────────────────

    @mod.command(name="unban", description="Unban a user by ID.")
    @app_commands.describe(user_id="User ID to unban", reason="Reason")
    async def mod_unban(self, interaction: discord.Interaction,
                        user_id: str, reason: str = "No reason provided"):
        try:
            uid = int(user_id)
        except ValueError:
            await self._deny(interaction, "Invalid user ID.")
            return
        try:
            user = await self.bot.fetch_user(uid)
            await interaction.guild.unban(user, reason=f"[{interaction.user}] {reason}")
        except discord.NotFound:
            await self._deny(interaction, "That user is not banned or doesn't exist.")
            return
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to unban users.")
            return
        await self._log_and_respond(interaction, "unban", user, reason)

    # ── /mod softban ───────────────────────────────────────────────────────────

    @mod.command(name="softban", description="Ban and immediately unban (clears messages).")
    @app_commands.describe(member="Member to softban", reason="Reason")
    async def mod_softban(self, interaction: discord.Interaction, member: discord.Member,
                          reason: str = "No reason provided"):
        if not await self._resolve_member(interaction, member):
            return
        try:
            await interaction.guild.ban(member, reason=f"[Softban] [{interaction.user}] {reason}",
                                        delete_message_days=7)
            await interaction.guild.unban(member, reason="Softban — message cleanup")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to ban/unban members.")
            return
        await self._log_and_respond(interaction, "softban", member, reason)

    # ── /mod purge ─────────────────────────────────────────────────────────────

    @mod.command(name="purge", description="Bulk delete messages from a channel.")
    @app_commands.describe(amount="Number of messages to delete (1–100)",
                           member="Only delete messages from this member (optional)")
    async def mod_purge(self, interaction: discord.Interaction,
                        amount: app_commands.Range[int, 1, 100] = 10,
                        member: discord.Member = None):
        await interaction.response.defer(ephemeral=True)
        channel = interaction.channel

        def check(msg):
            if member:
                return msg.author.id == member.id
            return True

        try:
            deleted = await channel.purge(limit=amount, check=check, bulk=True)
        except discord.Forbidden:
            await interaction.followup.send(
                embed=PremiumEmbed.error("Permission Denied", "I cannot delete messages here."),
                ephemeral=True
            )
            return
        target_text = f" from {member.mention}" if member else ""
        await self.db.log_mod_action(interaction.guild.id, member.id if member else 0,
                                     interaction.user.id, "purge",
                                     f"Purged {len(deleted)} messages{target_text}")
        await interaction.followup.send(
            embed=PremiumEmbed.success("Purge Complete",
                                       f"Deleted **{len(deleted)}** message(s){target_text}."),
            ephemeral=True
        )

    # ── /mod slowmode ──────────────────────────────────────────────────────────

    @mod.command(name="slowmode", description="Set slowmode for the current channel.")
    @app_commands.describe(seconds="Slowmode in seconds (0 to disable, max 21600)")
    async def mod_slowmode(self, interaction: discord.Interaction,
                           seconds: app_commands.Range[int, 0, 21600] = 0):
        try:
            await interaction.channel.edit(slowmode_delay=seconds)
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to edit this channel.")
            return
        msg = f"Slowmode {'disabled' if seconds == 0 else f'set to **{seconds}s**'} in {interaction.channel.mention}."
        await self.db.log_mod_action(interaction.guild.id, 0, interaction.user.id,
                                     "slowmode", f"{seconds}s in #{interaction.channel.name}")
        await interaction.response.send_message(
            embed=PremiumEmbed.success("Slowmode Updated", msg), ephemeral=True
        )

    # ── /mod nickname ──────────────────────────────────────────────────────────

    @mod.command(name="nickname", description="Change a member's nickname.")
    @app_commands.describe(member="Target member", nickname="New nickname (leave blank to reset)")
    async def mod_nickname(self, interaction: discord.Interaction,
                           member: discord.Member, nickname: str = ""):
        if not await self._resolve_member(interaction, member):
            return
        old_nick = member.display_name
        try:
            await member.edit(nick=nickname or None, reason=f"Nickname changed by {interaction.user}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to change this member's nickname.")
            return
        new_nick = member.display_name
        await self.db.log_mod_action(interaction.guild.id, member.id, interaction.user.id,
                                     "nickname", f"{old_nick} → {new_nick}")
        await interaction.response.send_message(
            embed=PremiumEmbed.success("Nickname Changed",
                                       f"{member.mention}: `{old_nick}` → `{new_nick}`"),
            ephemeral=True
        )

    # ── /mod lock ──────────────────────────────────────────────────────────────

    @mod.command(name="lock", description="Lock a channel (deny @everyone from sending messages).")
    @app_commands.describe(channel="Channel to lock (defaults to current)", reason="Reason")
    async def mod_lock(self, interaction: discord.Interaction,
                       channel: discord.TextChannel = None, reason: str = "Channel locked"):
        ch = channel or interaction.channel
        everyone = interaction.guild.default_role
        try:
            overwrite = ch.overwrites_for(everyone)
            overwrite.send_messages = False
            await ch.set_permissions(everyone, overwrite=overwrite,
                                      reason=f"[Lock] [{interaction.user}] {reason}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to edit that channel.")
            return
        await self.db.log_mod_action(interaction.guild.id, 0, interaction.user.id,
                                     "lock", f"#{ch.name}: {reason}")
        await interaction.response.send_message(
            embed=PremiumEmbed.error("🔒 Channel Locked",
                                     f"{ch.mention} has been locked.\n**Reason:** {reason}"),
            ephemeral=False
        )

    # ── /mod unlock ────────────────────────────────────────────────────────────

    @mod.command(name="unlock", description="Unlock a channel.")
    @app_commands.describe(channel="Channel to unlock (defaults to current)", reason="Reason")
    async def mod_unlock(self, interaction: discord.Interaction,
                         channel: discord.TextChannel = None, reason: str = "Channel unlocked"):
        ch = channel or interaction.channel
        everyone = interaction.guild.default_role
        try:
            overwrite = ch.overwrites_for(everyone)
            overwrite.send_messages = None
            await ch.set_permissions(everyone, overwrite=overwrite,
                                      reason=f"[Unlock] [{interaction.user}] {reason}")
        except discord.Forbidden:
            await self._deny(interaction, "I don't have permission to edit that channel.")
            return
        await self.db.log_mod_action(interaction.guild.id, 0, interaction.user.id,
                                     "unlock", f"#{ch.name}: {reason}")
        await interaction.response.send_message(
            embed=PremiumEmbed.success("🔓 Channel Unlocked",
                                       f"{ch.mention} has been unlocked.\n**Reason:** {reason}"),
            ephemeral=False
        )

    # ── /mod role ──────────────────────────────────────────────────────────────

    @mod.command(name="role", description="Add or remove a role from a member.")
    @app_commands.describe(member="Target member", role="Role to add or remove")
    async def mod_role(self, interaction: discord.Interaction,
                       member: discord.Member, role: discord.Role):
        if role >= interaction.guild.me.top_role:
            await self._deny(interaction, "I cannot assign a role equal to or higher than my top role.")
            return
        if role >= interaction.user.top_role and interaction.user.id != interaction.guild.owner_id:
            await self._deny(interaction, "You cannot assign a role equal to or higher than yours.")
            return
        if role in member.roles:
            await member.remove_roles(role, reason=f"Role removed by {interaction.user}")
            action = "removed"
        else:
            await member.add_roles(role, reason=f"Role added by {interaction.user}")
            action = "added"
        await self.db.log_mod_action(interaction.guild.id, member.id, interaction.user.id,
                                     f"role_{action}", f"{role.name} {action}")
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "Role Updated",
                f"Role {role.mention} {action} {'to' if action == 'added' else 'from'} {member.mention}."
            ),
            ephemeral=True
        )

    # ── /mod history ───────────────────────────────────────────────────────────

    @mod.command(name="history", description="View moderation history for a member.")
    @app_commands.describe(member="Target member")
    async def mod_history(self, interaction: discord.Interaction, member: discord.Member):
        records = await self.db.get_mod_history(interaction.guild.id, member.id, limit=10)
        warn_count = await self.db.get_warning_count(interaction.guild.id, member.id)
        if not records:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("No History", f"{member.mention} has no moderation history."),
                ephemeral=True
            )
            return
        lines = []
        for action, mod_id, reason, dur, ts in records:
            dur_text = f" ({format_duration(dur)})" if dur else ""
            lines.append(f"`{action.upper()}{dur_text}` — {reason} — <@{mod_id}> <t:{int(ts)}:R>")
        embed = PremiumEmbed.security(
            f"Mod History — {member.display_name}",
            "\n".join(lines)
        )
        embed.add_field(name="Warnings", value=str(warn_count), inline=True)
        embed.add_field(name="Actions", value=str(len(records)), inline=True)
        embed.set_thumbnail(url=member.display_avatar.url)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup_moderation(bot, db: SecurityDatabase):
    await bot.add_cog(ModerationCog(bot, db))
    log.info("ModerationCog loaded.")
