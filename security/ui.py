"""
VeyraShield Security Dashboard — premium embeds with real data only.
"""
import datetime
import discord
from infrastructure.embeds import PremiumEmbed


class SecurityDashboardEmbed(PremiumEmbed):
    """Full security dashboard with real values only."""

    def __init__(self, guild_name: str, score: int, lockdown: bool):
        if score >= 80:
            color = self.SUCCESS_COLOR
            shield_icon = "🟢"
        elif score >= 50:
            color = self.WARN_COLOR
            shield_icon = "🟡"
        else:
            color = self.ERROR_COLOR
            shield_icon = "🔴"

        status_text = "🔒 LOCKDOWN" if lockdown else "✅ Normal"
        super().__init__(
            title=f"🛡️ VeyraShield Dashboard — {guild_name}",
            description=f"**Security Status:** {status_text}",
            color=color
        )
        self.add_field(name=f"{shield_icon} Security Score", value=f"**{score}**/100", inline=True)
        self.add_field(name="Lockdown", value="**Active**" if lockdown else "**Off**", inline=True)

    def add_incidents(self, incidents: list):
        if not incidents:
            self.add_field(name="Recent Incidents", value="✅ No recent incidents.", inline=False)
            return
        lines = []
        for inc in incidents[:5]:
            # type, target_id, user_id, reason, timestamp
            ts = int(inc[4])
            lines.append(f"`{inc[0].upper()}` — <@{inc[2]}> — {inc[3][:60]} <t:{ts}:R>")
        self.add_field(name="Recent Incidents", value="\n".join(lines), inline=False)


class FullSecurityDashboard(PremiumEmbed):
    """
    Complete security dashboard showing all real values:
    threat score, raid status, automod, warnings, timeouts, bans,
    security score, last incident, recent actions.
    """

    def __init__(
        self,
        guild: discord.Guild,
        security_score: int,
        threat_level: int,
        lockdown: bool,
        raid_active: bool,
        enabled_protections: int,
        total_protections: int,
        warning_count: int,
        timeout_count: int,
        ban_count: int,
        last_incident: tuple | None,
        recent_actions: list,
    ):
        # Overall color based on threat
        if threat_level >= 60 or lockdown:
            color = PremiumEmbed.ERROR_COLOR
        elif threat_level >= 30 or raid_active:
            color = PremiumEmbed.WARN_COLOR
        else:
            color = PremiumEmbed.SUCCESS_COLOR

        shield_status = (
            "🔒 **LOCKDOWN ACTIVE**" if lockdown
            else ("⚠️ **RAID MODE**" if raid_active else "✅ **Operational**")
        )

        super().__init__(
            title=f"🛡️ VeyraShield — {guild.name}",
            description=shield_status,
            color=color
        )

        # Row 1 — scores
        self.add_field(
            name="🔐 Security Score",
            value=f"**{security_score}**/100",
            inline=True
        )
        self.add_field(
            name="⚠️ Threat Level",
            value=f"**{threat_level}**/100",
            inline=True
        )
        self.add_field(
            name="🛡️ Raid Status",
            value="🔴 **Active**" if raid_active else "🟢 **Clear**",
            inline=True
        )

        # Row 2 — automod
        self.add_field(
            name="🤖 AutoMod",
            value=f"**{enabled_protections}**/{total_protections} active",
            inline=True
        )
        self.add_field(
            name="⚠️ Warnings",
            value=f"**{warning_count}**",
            inline=True
        )
        self.add_field(
            name="⏱️ Timeouts",
            value=f"**{timeout_count}**",
            inline=True
        )

        # Row 3 — action counts
        self.add_field(
            name="🔨 Bans",
            value=f"**{ban_count}**",
            inline=True
        )
        members = guild.member_count or 0
        self.add_field(
            name="👥 Members",
            value=f"**{members:,}**",
            inline=True
        )
        self.add_field(name="\u200b", value="\u200b", inline=True)

        # Last incident
        if last_incident:
            inc_type, inc_reason, inc_ts = last_incident
            self.add_field(
                name="🕐 Last Incident",
                value=f"`{inc_type.upper()}` — {inc_reason[:60]} <t:{int(inc_ts)}:R>",
                inline=False
            )
        else:
            self.add_field(name="🕐 Last Incident", value="No incidents recorded.", inline=False)

        # Recent actions
        if recent_actions:
            lines = []
            for action, user_id, mod_id, reason, ts in recent_actions[:5]:
                lines.append(f"`{action.upper()}` <@{user_id}> by <@{mod_id}> <t:{int(ts)}:R>")
            self.add_field(name="📋 Recent Actions", value="\n".join(lines), inline=False)
        else:
            self.add_field(name="📋 Recent Actions", value="No recent actions.", inline=False)

        if guild.icon:
            self.set_thumbnail(url=guild.icon.url)


class AutoModStatusEmbed(PremiumEmbed):
    """Displays current AutoMod configuration for all protections."""

    PROTECTION_LABELS = {
        "spam":          "Anti Spam",
        "invite":        "Anti Invite",
        "link":          "Anti Link",
        "discord_scam":  "Anti Discord Scam",
        "phishing":      "Anti Phishing",
        "mention_spam":  "Anti Mention Spam",
        "emoji_spam":    "Anti Emoji Spam",
        "mass_ping":     "Anti Mass Ping",
        "caps":          "Anti Caps",
        "unicode_abuse": "Anti Unicode Abuse",
        "zalgo":         "Anti Zalgo",
        "token_leak":    "Anti Token Leak",
        "advertisement": "Anti Advertisement",
        "selfbot":       "Anti Selfbot",
    }

    def __init__(self, guild_name: str, settings: dict):
        super().__init__(
            title=f"🤖 AutoMod Configuration — {guild_name}",
            description="Current automod protection status.",
            color=PremiumEmbed.BRAND_COLOR
        )
        lines = []
        for key, label in self.PROTECTION_LABELS.items():
            cfg = settings.get(key, {})
            enabled = cfg.get("enabled", False)
            action = cfg.get("action", "?")
            threshold = cfg.get("threshold", "?")
            icon = "🟢" if enabled else "🔴"
            lines.append(f"{icon} **{label}** — action: `{action}`, threshold: `{threshold}`")
        self.add_field(name="Protections", value="\n".join(lines), inline=False)
