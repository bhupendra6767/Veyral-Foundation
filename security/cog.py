"""
VeyraShield Security Cog — central command hub for all security features.
Registers: SecurityCog, SecurityEvents, LoggingCog, ModerationCog.
"""
import discord
from discord.ext import commands
from discord import app_commands

from security.database import SecurityDatabase
from security.shield import VeyraShield
from security.automod import AutoModEngine
from security.raid import AntiRaidEngine
from security.logging import SecurityLogger, LoggingCog, ALL_EVENTS
from security.moderation import ModerationCog
from security.ui import FullSecurityDashboard, AutoModStatusEmbed, SecurityDashboardEmbed
from infrastructure.permissions import founder_only
from infrastructure.embeds import PremiumEmbed
from infrastructure.ui import UIManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")


class SecurityCog(commands.Cog):
    """
    VeyraShield command hub.
    Covers: status dashboard, lockdown, whitelist, automod config, raid config, log channels.
    """

    def __init__(self, bot, db: SecurityDatabase, shield: VeyraShield,
                 automod: AutoModEngine, raid: AntiRaidEngine, sec_logger: SecurityLogger):
        self.bot = bot
        self.db = db
        self.shield = shield
        self.automod = automod
        self.raid = raid
        self.sec_logger = sec_logger

    # ── /security group ────────────────────────────────────────────────────────

    security_group = app_commands.Group(
        name="security",
        description="VeyraShield Enterprise Security management."
    )

    # ── /security status ───────────────────────────────────────────────────────

    @security_group.command(name="status", description="View the full VeyraShield dashboard.")
    @founder_only()
    async def sec_status(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)

        g = interaction.guild.id
        settings     = await self.db.get_settings(g)
        threat_level = await self.db.get_guild_threat_level(g)
        raid_config  = await self.db.get_raid_config(g)
        automod_cfg  = await self.db.get_automod_settings(g)
        warn_count   = await self.db.get_guild_warning_count(g)
        timeout_count= await self.db.get_action_count(g, "timeout")
        ban_count    = await self.db.get_action_count(g, "ban")
        last_inc     = await self.db.get_last_incident(g)
        recent_acts  = await self.db.get_recent_mod_actions(g, limit=5)

        enabled = sum(1 for v in automod_cfg.values() if v.get("enabled"))
        total   = len(automod_cfg)

        embed = FullSecurityDashboard(
            guild=interaction.guild,
            security_score=settings["security_score"],
            threat_level=threat_level,
            lockdown=settings["lockdown_status"],
            raid_active=raid_config.get("raid_mode_active", False),
            enabled_protections=enabled,
            total_protections=total,
            warning_count=warn_count,
            timeout_count=timeout_count,
            ban_count=ban_count,
            last_incident=last_inc,
            recent_actions=recent_acts,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /security lockdown ─────────────────────────────────────────────────────

    @security_group.command(name="lockdown", description="Engage emergency lockdown mode.")
    @founder_only()
    async def sec_lockdown(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)

        embed = PremiumEmbed.error(
            "⚠️ EMERGENCY LOCKDOWN",
            "This will lock all public channels, save current permissions, "
            "and disable message sending for @everyone.\n\nProceed?"
        )
        confirmed = await UIManager.prompt_confirmation(interaction, embed)
        if not confirmed:
            return await interaction.followup.send(
                embed=PremiumEmbed.info("Cancelled", "Lockdown aborted."), ephemeral=True
            )

        await self.shield.execute_lockdown(interaction.guild, True, interaction.user.id)
        await interaction.followup.send(
            embed=PremiumEmbed.error("🔒 Lockdown Engaged",
                                     "VeyraShield has locked down the server.\nUse `/security unlock` to restore."),
            ephemeral=False
        )

    # ── /security unlock ───────────────────────────────────────────────────────

    @security_group.command(name="unlock", description="Disengage lockdown and restore permissions.")
    @founder_only()
    async def sec_unlock(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)

        await self.shield.execute_lockdown(interaction.guild, False, interaction.user.id)
        await interaction.response.send_message(
            embed=PremiumEmbed.success("🔓 Lockdown Lifted",
                                       "VeyraShield has restored channel permissions."),
            ephemeral=False
        )

    # ── /security whitelist ────────────────────────────────────────────────────

    @security_group.command(name="whitelist", description="Manage trusted users (bypass security).")
    @app_commands.choices(action=[
        app_commands.Choice(name="Add",    value="add"),
        app_commands.Choice(name="Remove", value="remove"),
        app_commands.Choice(name="View",   value="view"),
    ])
    @founder_only()
    async def sec_whitelist(self, interaction: discord.Interaction,
                            action: str,
                            target: discord.User = None,
                            reason: str = "Trusted"):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)

        if action == "view":
            entries = await self.db.get_whitelist(interaction.guild.id)
            if not entries:
                return await interaction.response.send_message("Whitelist is empty.", ephemeral=True)
            lines = [f"<@{e[0]}> (`{e[0]}`) — {e[2]} — added by <@{e[3]}>" for e in entries]
            return await interaction.response.send_message(
                embed=PremiumEmbed.info("Security Whitelist", "\n".join(lines)), ephemeral=True
            )

        if not target:
            return await interaction.response.send_message("Target required.", ephemeral=True)

        if action == "add":
            await self.db.add_whitelist(interaction.guild.id, target.id, "user", reason, interaction.user.id)
            await interaction.response.send_message(
                embed=PremiumEmbed.success("Whitelisted", f"{target.mention} added to security whitelist."),
                ephemeral=True
            )
        elif action == "remove":
            removed = await self.db.remove_whitelist(interaction.guild.id, target.id)
            msg = f"{target.mention} removed from whitelist." if removed else "User not found in whitelist."
            embed = PremiumEmbed.success("Removed", msg) if removed else PremiumEmbed.error("Not Found", msg)
            await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /security automod (subgroup) ───────────────────────────────────────────

    automod_group = app_commands.Group(
        name="automod",
        description="Configure AutoMod protections.",
        parent=security_group  # type: ignore[arg-type]
    )

    @automod_group.command(name="status", description="View all AutoMod protection statuses.")
    @founder_only()
    async def automod_status(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        settings = await self.db.get_automod_settings(interaction.guild.id)
        embed = AutoModStatusEmbed(interaction.guild.name, settings)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @automod_group.command(name="set", description="Configure an AutoMod protection.")
    @app_commands.describe(
        protection="Which protection to configure",
        enabled="Enable or disable",
        action="Action to take (warn/delete/timeout/kick/ban)",
        threshold="Trigger threshold (messages/mentions/emoji count/percentage)",
        timeout_duration="Timeout duration in seconds (for timeout action)",
        warn_first="Issue warning on first violation before applying action"
    )
    @app_commands.choices(protection=[
        app_commands.Choice(name=n, value=v) for v, n in [
            ("spam", "Anti Spam"), ("invite", "Anti Invite"), ("link", "Anti Link"),
            ("discord_scam", "Anti Discord Scam"), ("phishing", "Anti Phishing"),
            ("mention_spam", "Anti Mention Spam"), ("emoji_spam", "Anti Emoji Spam"),
            ("mass_ping", "Anti Mass Ping"), ("caps", "Anti Caps"),
            ("unicode_abuse", "Anti Unicode Abuse"), ("zalgo", "Anti Zalgo"),
            ("token_leak", "Anti Token Leak"), ("advertisement", "Anti Advertisement"),
            ("selfbot", "Anti Selfbot"),
        ]
    ])
    @app_commands.choices(action=[
        app_commands.Choice(name="Delete message only", value="delete"),
        app_commands.Choice(name="Warn user",           value="warn"),
        app_commands.Choice(name="Timeout user",        value="timeout"),
        app_commands.Choice(name="Kick user",           value="kick"),
        app_commands.Choice(name="Ban user",            value="ban"),
    ])
    @founder_only()
    async def automod_set(self, interaction: discord.Interaction,
                          protection: str, enabled: bool = None,
                          action: str = None, threshold: int = None,
                          timeout_duration: int = None, warn_first: bool = None):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)

        kwargs = {}
        if enabled       is not None: kwargs["enabled"]          = int(enabled)
        if action        is not None: kwargs["action"]           = action
        if threshold     is not None: kwargs["threshold"]        = threshold
        if timeout_duration is not None: kwargs["timeout_duration"] = timeout_duration
        if warn_first    is not None: kwargs["warn_first"]       = int(warn_first)

        if not kwargs:
            return await interaction.response.send_message(
                "Provide at least one setting to change.", ephemeral=True
            )

        await self.db.set_automod_protection(interaction.guild.id, protection, **kwargs)
        self.automod.invalidate_cache(interaction.guild.id)

        changes = ", ".join(f"{k}={v}" for k, v in kwargs.items())
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "AutoMod Updated",
                f"**{protection.replace('_', ' ').title()}** updated: `{changes}`"
            ),
            ephemeral=True
        )

    @automod_group.command(name="ignore", description="Ignore a channel or role for a protection.")
    @app_commands.describe(
        protection="Which protection",
        channel="Channel to ignore (optional)",
        role="Role to ignore (optional)",
        remove="Remove an existing ignore instead of adding"
    )
    @app_commands.choices(protection=[
        app_commands.Choice(name=n, value=v) for v, n in [
            ("spam", "Anti Spam"), ("invite", "Anti Invite"), ("link", "Anti Link"),
            ("discord_scam", "Anti Discord Scam"), ("phishing", "Anti Phishing"),
            ("mention_spam", "Anti Mention Spam"), ("emoji_spam", "Anti Emoji Spam"),
            ("mass_ping", "Anti Mass Ping"), ("caps", "Anti Caps"),
            ("unicode_abuse", "Anti Unicode Abuse"), ("zalgo", "Anti Zalgo"),
            ("token_leak", "Anti Token Leak"), ("advertisement", "Anti Advertisement"),
            ("selfbot", "Anti Selfbot"),
        ]
    ])
    @founder_only()
    async def automod_ignore(self, interaction: discord.Interaction,
                             protection: str,
                             channel: discord.TextChannel = None,
                             role: discord.Role = None,
                             remove: bool = False):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        if not channel and not role:
            return await interaction.response.send_message(
                "Provide a channel or role.", ephemeral=True
            )
        target = channel or role
        target_type = "channel" if channel else "role"

        if remove:
            ok = await self.db.remove_automod_ignore(interaction.guild.id, protection, target.id)
            msg = f"Removed {target.mention} from `{protection}` ignores." if ok else "Not found in ignores."
            embed = PremiumEmbed.success("Removed", msg) if ok else PremiumEmbed.error("Not Found", msg)
        else:
            await self.db.add_automod_ignore(interaction.guild.id, protection, target.id, target_type)
            embed = PremiumEmbed.success(
                "Ignore Added",
                f"{target.mention} will be ignored by `{protection.replace('_', ' ').title()}`."
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /security raid (subgroup) ──────────────────────────────────────────────

    raid_group = app_commands.Group(
        name="raid",
        description="Anti-Raid configuration.",
        parent=security_group  # type: ignore[arg-type]
    )

    @raid_group.command(name="status", description="View anti-raid status and recent join activity.")
    @founder_only()
    async def raid_status(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)

        config = await self.db.get_raid_config(interaction.guild.id)
        recent_joins = await self.db.get_recent_joins(interaction.guild.id, 300)
        young_joins  = [j for j in recent_joins if j[1] < config.get("min_account_age_days", 7)]

        embed = PremiumEmbed.security(
            f"🛡️ Anti-Raid Status — {interaction.guild.name}",
            f"**Raid Mode:** {'🔴 Active' if config['raid_mode_active'] else '🟢 Clear'}\n"
            f"**Join Rate Detection:** {'Enabled' if config['join_rate_enabled'] else 'Disabled'}\n"
            f"**Threshold:** {config['join_rate_threshold']} joins / {config['join_rate_window']}s\n"
            f"**Min Account Age:** {config['min_account_age_days']} days\n"
            f"**Auto-Lockdown:** {'Yes' if config['auto_lockdown'] else 'No'}"
        )
        embed.add_field(name="Joins (last 5m)", value=str(len(recent_joins)), inline=True)
        embed.add_field(name="Young Accounts (5m)", value=str(len(young_joins)), inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @raid_group.command(name="config", description="Configure anti-raid settings.")
    @app_commands.describe(
        join_threshold="Max joins allowed in the time window",
        join_window="Time window in seconds",
        min_account_age="Minimum account age in days to join",
        auto_lockdown="Automatically lock channels on raid detection"
    )
    @founder_only()
    async def raid_config(self, interaction: discord.Interaction,
                          join_threshold: int = None, join_window: int = None,
                          min_account_age: int = None, auto_lockdown: bool = None):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)

        kwargs = {}
        if join_threshold  is not None: kwargs["join_rate_threshold"]  = join_threshold
        if join_window     is not None: kwargs["join_rate_window"]     = join_window
        if min_account_age is not None: kwargs["min_account_age_days"] = min_account_age
        if auto_lockdown   is not None: kwargs["auto_lockdown"]        = int(auto_lockdown)

        if not kwargs:
            return await interaction.response.send_message("No changes provided.", ephemeral=True)

        await self.db.set_raid_config(interaction.guild.id, **kwargs)
        changes = ", ".join(f"{k}={v}" for k, v in kwargs.items())
        await interaction.response.send_message(
            embed=PremiumEmbed.success("Raid Config Updated", f"Updated: `{changes}`"),
            ephemeral=True
        )

    @raid_group.command(name="disengage", description="Manually disengage active raid mode.")
    @founder_only()
    async def raid_disengage(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        await self.raid.disengage_raid_mode(interaction.guild, interaction.user.id)
        await interaction.response.send_message(
            embed=PremiumEmbed.success("Raid Mode Disengaged",
                                       "Raid mode has been manually turned off and channels unlocked."),
            ephemeral=True
        )

    # ── /security logs (subgroup) ──────────────────────────────────────────────

    logs_group = app_commands.Group(
        name="logs",
        description="Configure security logging channels.",
        parent=security_group  # type: ignore[arg-type]
    )

    @logs_group.command(name="set", description="Set a log channel for an event type.")
    @app_commands.describe(
        event="Event type to log",
        channel="Channel to send logs to"
    )
    @app_commands.choices(event=[
        app_commands.Choice(name="All Events (catch-all)", value="all"),
        app_commands.Choice(name="Message Delete",  value="message_delete"),
        app_commands.Choice(name="Message Edit",    value="message_edit"),
        app_commands.Choice(name="Member Join",     value="member_join"),
        app_commands.Choice(name="Member Leave",    value="member_leave"),
        app_commands.Choice(name="Role Events",     value="role_create"),
        app_commands.Choice(name="Channel Events",  value="channel_create"),
        app_commands.Choice(name="Voice Events",    value="voice_join"),
        app_commands.Choice(name="Timeouts",        value="timeout"),
        app_commands.Choice(name="Kicks",           value="kick"),
        app_commands.Choice(name="Bans",            value="ban"),
        app_commands.Choice(name="Server Settings", value="server_settings"),
    ])
    @founder_only()
    async def logs_set(self, interaction: discord.Interaction,
                       event: str, channel: discord.TextChannel):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        await self.db.set_log_channel(interaction.guild.id, event, channel.id)
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "Log Channel Set",
                f"**{event.replace('_', ' ').title()}** events → {channel.mention}"
            ),
            ephemeral=True
        )

    @logs_group.command(name="remove", description="Remove a logging channel.")
    @app_commands.choices(event=[
        app_commands.Choice(name=e.replace("_", " ").title(), value=e)
        for e in ["all", "message_delete", "message_edit", "member_join", "member_leave",
                  "role_create", "channel_create", "voice_join", "timeout", "kick", "ban",
                  "server_settings"]
    ])
    @founder_only()
    async def logs_remove(self, interaction: discord.Interaction, event: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        removed = await self.db.remove_log_channel(interaction.guild.id, event)
        msg = f"Logging for `{event}` removed." if removed else "No log channel was set for that event."
        embed = PremiumEmbed.success("Removed", msg) if removed else PremiumEmbed.error("Not Found", msg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @logs_group.command(name="status", description="View all configured log channels.")
    @founder_only()
    async def logs_status(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        channels = await self.db.get_all_log_channels(interaction.guild.id)
        if not channels:
            return await interaction.response.send_message(
                embed=PremiumEmbed.info("No Log Channels", "No log channels configured. Use `/security logs set` to set one."),
                ephemeral=True
            )
        lines = [f"`{evt.replace('_', ' ').title()}` → <#{ch_id}>" for evt, ch_id in channels]
        await interaction.response.send_message(
            embed=PremiumEmbed.info("Configured Log Channels", "\n".join(lines)),
            ephemeral=True
        )


# ── setup() ────────────────────────────────────────────────────────────────────

async def setup(bot):
    """Registers all VeyraShield cogs: Security, Events, Logging, Moderation."""
    from security.events import SecurityEvents

    db = SecurityDatabase(bot.db)
    await db.init_schema()

    sec_logger = SecurityLogger(db, bot)
    automod    = AutoModEngine(db, bot)
    raid       = AntiRaidEngine(db, bot)
    shield     = VeyraShield(db, bot)

    # Attach engines to bot for cross-cog access
    bot.automod_engine    = automod
    bot.security_logger   = sec_logger
    bot.veyra_shield      = shield

    # Refresh raid state for all already-loaded guilds
    for guild in bot.guilds:
        try:
            await raid.refresh_raid_state(guild.id)
        except Exception:
            pass

    # Run startup validation — never blocks startup
    try:
        validation = await shield.validate_startup()
        ok = sum(1 for s in validation.values() if s.startswith("ok"))
        total = len(validation)
        log.info(f"VeyraShield startup validation: {ok}/{total} systems OK")
    except Exception as e:
        log.error(f"VeyraShield startup validation failed: {e}")

    await bot.add_cog(SecurityCog(bot, db, shield, automod, raid, sec_logger))
    await bot.add_cog(SecurityEvents(bot, shield, raid))
    await bot.add_cog(LoggingCog(bot, sec_logger, db))
    await bot.add_cog(ModerationCog(bot, db))

    log.info("VeyraShield loaded: SecurityCog + SecurityEvents + LoggingCog + ModerationCog")
