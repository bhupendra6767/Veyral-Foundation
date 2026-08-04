import discord
import asyncio
import datetime
import time
import traceback
from infrastructure.database import InfrastructureDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("system")

# Version stamp embedded in every content embed footer.
# Incrementing this causes /repair and /rebuild to edit all stale embeds in place.
CONTENT_VERSION = "5c"


# ── Panel button views (persistent, used by the setup engine) ─────────────────

class RulesAckView(discord.ui.View):
    """Acknowledgement bar posted beneath the rules embed."""
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(
            label="I've Read the Rules", style=discord.ButtonStyle.success,
            custom_id="veyra_rules_ack", emoji="✅",
        ))
        self.add_item(discord.ui.Button(
            label="Appeal a Decision", style=discord.ButtonStyle.secondary,
            custom_id="veyra_rules_appeal", emoji="📩",
        ))


class SupportQuickView(discord.ui.View):
    """Quick-access ticket button for informational channels."""
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(
            label="Open a Ticket", style=discord.ButtonStyle.primary,
            custom_id="veyra_open_ticket_quick", emoji="🎫",
        ))


class VerificationSupportView(discord.ui.View):
    """Verification panel: verify button + fallback support button."""
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(
            label="Verify to Enter", style=discord.ButtonStyle.success,
            custom_id="veyra_verify_btn", emoji="✅",
        ))
        self.add_item(discord.ui.Button(
            label="Need Help?", style=discord.ButtonStyle.secondary,
            custom_id="veyra_open_ticket_quick", emoji="🆘",
        ))


class SetupEngine:
    """Engine responsible for building and maintaining the server infrastructure."""

    CATEGORIES = {
        "INFORMATION": "📜・INFORMATION",
        "COMMUNITY": "💬・COMMUNITY",
        "SUPPORT": "🎫・SUPPORT",
        "MINECRAFT": "⛏️・MINECRAFT",
        "DOWNLOADS": "📥・DOWNLOADS",
        "EVENTS": "🎉・EVENTS",
        "MEDIA": "🖼️・MEDIA",
        "STAFF": "🛡️・STAFF",
        "MANAGEMENT": "👑・MANAGEMENT",
        "SYSTEM": "⚙️・SYSTEM",
        "LOGS": "📋・LOGS",
        "VOICE": "🔊・VOICE",
    }

    ROLES = [
        ("Founder",       "👑・Founder",       discord.Color.dark_purple(), True,  True,  discord.Permissions(administrator=True)),
        ("Owner",         "👑・Owner",         discord.Color.red(),         True,  True,  discord.Permissions(administrator=True)),
        ("Manager",       "⚙️・Manager",       discord.Color.orange(),      True,  True,  discord.Permissions(manage_guild=True, manage_channels=True, manage_roles=True, kick_members=True, ban_members=True)),
        ("Administrator", "🛡️・Administrator", discord.Color.red(),         True,  True,  discord.Permissions(administrator=True)),
        ("Moderator",     "⚔️・Moderator",     discord.Color.blue(),        True,  True,  discord.Permissions(kick_members=True, ban_members=True, manage_messages=True, mute_members=True, deafen_members=True)),
        ("Support",       "🤝・Support",       discord.Color.teal(),        False, True,  discord.Permissions(manage_messages=True, read_messages=True, send_messages=True)),
        ("Developer",     "💻・Developer",     discord.Color.green(),       False, True,  discord.Permissions(manage_guild=True, manage_channels=True)),
        ("Builder",       "👷・Builder",       discord.Color.yellow(),      False, True,  discord.Permissions(manage_channels=True)),
        ("Media",         "📸・Media",         discord.Color.magenta(),     False, True,  discord.Permissions(mention_everyone=True)),
        ("Partner",       "🤝・Partner",       discord.Color.gold(),        False, False, discord.Permissions(read_messages=True, send_messages=True)),
        ("Verified",      "✅・Verified",      discord.Color.default(),     False, False, discord.Permissions(read_messages=True, send_messages=True, add_reactions=True)),
        ("Member",        "👤・Member",        discord.Color.light_grey(),  False, False, discord.Permissions(read_messages=True, send_messages=True)),
        ("Bots",          "🤖・Bots",          discord.Color.dark_grey(),   False, False, discord.Permissions(read_messages=True, send_messages=True)),
        ("Muted",         "🔇・Muted",         discord.Color.darker_grey(), False, False, discord.Permissions(send_messages=False, add_reactions=False)),
    ]

    CHANNELS = {
        "INFORMATION": [
            ("rules",         "📜・rules",         "📜 Official server rules — Read carefully before participating. All members are expected to follow these guidelines at all times. Ignorance of the rules is not an excuse. Last reviewed by staff.", discord.ChannelType.text, 0),
            ("announcements", "📢・announcements", "📢 Official server announcements from the Veyra staff team — New features, scheduled maintenance, events, policy updates, and community news. Enable notifications to stay informed.", discord.ChannelType.text, 0),
            ("updates",       "🔄・updates",       "🔄 Veyra Enterprise patch notes and changelog — Minor server changes, bot updates, permission adjustments, and infrastructure improvements. Archived for your reference.", discord.ChannelType.text, 0),
            ("faq",           "❓・faq",           "❓ Frequently Asked Questions — Before opening a support ticket, check here first. Covers verification, tickets, roles, bans, appeals, and common issues. Updated regularly by staff.", discord.ChannelType.text, 0),
            ("roles",         "🎭・roles",         "🎭 Community role directory — Learn about the full role hierarchy, how to earn community roles, and what permissions each role grants. Verified members unlock exclusive server channels.", discord.ChannelType.text, 0),
        ],
        "COMMUNITY": [
            ("general",      "💬・general",      "💬 Main community hub — Introduce yourself, chat with fellow members, share ideas, and enjoy the conversation. Keep it friendly, on-topic, and respectful. Read #rules before posting.", discord.ChannelType.text, 5),
            ("suggestions",  "💡・suggestions",  "💡 Community suggestions board — Submit improvement ideas using /suggest. The community votes and staff reviews top suggestions. Be constructive, specific, and respectful in all submissions.", discord.ChannelType.text, 30),
            ("commands",     "🤖・commands",     "🤖 Bot command channel — Use all Veyra Enterprise bot commands here to keep other channels clean. Check /help for a full list of available commands and their usage.", discord.ChannelType.text, 0),
            ("giveaways",    "🎉・giveaways",    "🎉 Community giveaways and prize events — React or enter to participate in active giveaways hosted by the staff team. Winners are announced here. Check back frequently for new drops.", discord.ChannelType.text, 0),
            ("events",       "📆・events",       "📆 Server events and scheduled activities — Tournament announcements, community challenges, special events, and participation details. Check here to plan ahead and register early.", discord.ChannelType.text, 0),
            ("gallery",      "📷・gallery",      "📷 Community media gallery — Share screenshots, artwork, builds, and creative content with the community. Image and video posts only. Tag staff for featured content.", discord.ChannelType.text, 0),
            ("clips",        "🎥・clips",        "🎥 Highlights and gameplay clips — Share your best plays, funny moments, and creative video content. Impress the community. Respect content guidelines — no offensive material.", discord.ChannelType.text, 0),
        ],
        "SUPPORT": [
            ("support", "🤝・support", "🤝 Quick community support — Post general questions here for fast help from staff or experienced members. For sensitive issues, private matters, or complex problems, use #tickets to open a private case.", discord.ChannelType.text, 0),
            ("tickets", "🎫・tickets", "🎫 Veyra Support Center — Open a private support ticket with the staff team. Choose your department from the panel below. Provide full details for fastest resolution. Response time: 1–4 hours.", discord.ChannelType.text, 0),
        ],
        "MINECRAFT": [
            ("minecraft-news", "📰・minecraft-news", "📰 Automated Minecraft intelligence feed — Java Edition releases, Bedrock updates, snapshot builds, and community announcements. Powered by the Veyra Content Engine. Notifications recommended.", discord.ChannelType.text, 0),
            ("server-chat",    "🎮・server-chat",    "🎮 Discord ↔ Minecraft live bridge — Messages posted here are relayed to in-game chat in real time, and vice versa. Keep it friendly — in-game rules apply here too.", discord.ChannelType.text, 0),
        ],
        "DOWNLOADS": [
            ("mod-updates",    "📦・mod-updates",    "📦 Mod release tracker — Latest mod updates from Modrinth and CurseForge, delivered automatically. Subscribe for notifications when your installed mods receive new versions or critical patches.", discord.ChannelType.text, 0),
            ("plugin-updates", "🔌・plugin-updates", "🔌 Server plugin changelog — Version updates, breaking changes, and compatibility notices for all installed server plugins. Staff-posted only. Review before updating your client.", discord.ChannelType.text, 0),
            ("resourcepacks",  "🎨・resourcepacks",  "🎨 Resource pack library — Official and community-recommended resource packs for the best visual experience on the server. Includes installation guides and version compatibility notes.", discord.ChannelType.text, 0),
            ("datapacks",      "⚙️・datapacks",      "⚙️ Custom datapack releases — Community and staff-developed datapacks with full documentation, changelogs, and install instructions. Enhance your gameplay beyond vanilla limits.", discord.ChannelType.text, 0),
        ],
        "STAFF": [
            ("staff-chat", "🔒・staff-chat", "🛡️ Internal staff communications — Reserved exclusively for active staff members. Keep all discussions professional, confidential, and server-related. No sharing of staff-only information externally.", discord.ChannelType.text, 0),
        ],
        "MANAGEMENT": [
            ("manager-lounge", "🥃・manager-lounge", "☕ Manager private lounge — Strategy discussions, community governance decisions, and leadership coordination. Restricted to Manager rank and above. Handle sensitive matters with discretion.", discord.ChannelType.text, 0),
            ("admin-room",     "🔱・admin-room",     "🔱 Administrative operations room — Restricted to Administrators and Founders only. Used for sensitive decisions, ban reviews, staff appointments, and confidential governance matters.", discord.ChannelType.text, 0),
            ("developer-lab",  "💻・developer-lab",  "🧪 Development workspace — Bot integrations, infrastructure code, plugin development, and technical planning. Bug reports, feature branches, and architectural decisions are tracked here.", discord.ChannelType.text, 0),
        ],
        "LOGS": [
            ("security-logs", "🔒・security-logs", "🔐 VeyraShield security event log — Automated records of ban waves, raid detection events, lockdown triggers, and shield activity. Read-only for staff. Preserved for accountability.", discord.ChannelType.text, 0),
            ("join-logs",     "👋・join-logs",     "📋 Member join and leave log — Automatic tracking of all server joins, departures, and verification completions. Used for growth analytics and early raid pattern detection.", discord.ChannelType.text, 0),
            ("ticket-logs",   "🎫・ticket-logs",   "📁 Support ticket archive — Full HTML transcripts of every closed ticket, stored automatically for accountability and compliance. Accessible to staff and management only.", discord.ChannelType.text, 0),
            ("voice-logs",    "🔊・voice-logs",    "🔊 Voice activity log — Automated record of all voice channel joins, leaves, moves, server mutes, and deafens. Used for moderation auditing and staff accountability.", discord.ChannelType.text, 0),
            ("audit-logs",    "📋・audit-logs",    "🗂️ Discord audit log mirror — Tracks role changes, channel edits, permission modifications, member updates, and administrative actions in real time. Preserved for governance review.", discord.ChannelType.text, 0),
            ("bot-logs",      "🤖・bot-logs",      "🤖 Veyra Enterprise system log — Command usage, module events, health check results, errors, and runtime diagnostics. Used for debugging and performance monitoring by staff.", discord.ChannelType.text, 0),
        ],
        "SYSTEM": [
            ("verification",   "✅・verification",   "🔐 Member verification gateway — Complete the one-click verification process to unlock full access to the community. This system protects the server from automated bots and bad actors. Instant and secure.", discord.ChannelType.text, 0),
            ("system-status",  "🟢・system-status",  "📡 Veyra Enterprise live status dashboard — Real-time health monitoring for the bot, game server, database, and all connected services. Updated automatically. Check here before opening a support ticket.", discord.ChannelType.text, 0),
        ],
        "VOICE": [
            ("general-vc", "🔊・General VC", None, discord.ChannelType.voice, 0),
            ("gaming-vc",  "🎮・Gaming VC",  None, discord.ChannelType.voice, 0),
            ("staff-vc",   "🔒・Staff VC",   None, discord.ChannelType.voice, 0),
        ],
    }

    # Panel types managed by the engine
    PANEL_TYPES = ("verification", "tickets", "welcome", "suggestions")

    def __init__(self, db: InfrastructureDatabase):
        self.db = db

    # ── Retry helper ──────────────────────────────────────────────────────────

    async def request_with_retry(self, func, *args, **kwargs):
        retries = 5
        delay = 1.0
        for attempt in range(retries):
            try:
                return await func(*args, **kwargs)
            except discord.HTTPException as e:
                if e.status == 429:
                    retry_after = getattr(e, "retry_after", delay)
                    log.warning(f"[Setup Engine] HTTP 429 on {func.__name__}. Retrying in {retry_after:.2f}s (Attempt {attempt+1}/{retries}).")
                    await asyncio.sleep(retry_after)
                    delay *= 2.0
                else:
                    raise
        return await func(*args, **kwargs)

    # ── Validation helpers ────────────────────────────────────────────────────

    def validate_overwrites(self, guild: discord.Guild, overwrites: dict) -> dict:
        if not isinstance(overwrites, dict):
            return {}
        validated = {}
        for target, overwrite in overwrites.items():
            if target is None:
                continue
            if not (isinstance(target, (discord.Role, discord.Member, discord.User, discord.Object)) or hasattr(target, "id")):
                continue
            if isinstance(target, discord.Role) and target.id != guild.default_role.id:
                if guild.get_role(target.id) is None:
                    continue
            if isinstance(target, (discord.Member, discord.User)):
                if isinstance(target, discord.Member) and guild.get_member(target.id) is None:
                    continue
            if not isinstance(overwrite, discord.PermissionOverwrite):
                continue
            validated[target] = overwrite
        return validated

    def find_existing_role(self, guild, identifier, pretty_name):
        for r in guild.roles:
            if r.name.lower() in [identifier.lower(), pretty_name.lower()]:
                return r
        return None

    def find_existing_category(self, guild, identifier, pretty_name):
        for cat in guild.categories:
            if cat.name.lower() in [identifier.lower(), pretty_name.lower()]:
                return cat
        return None

    def find_existing_channel(self, guild, category, identifier, pretty_name, channel_type):
        if category:
            for ch in category.channels:
                if ch.type == channel_type and ch.name.lower() in [identifier.lower(), pretty_name.lower()]:
                    return ch
        for ch in guild.channels:
            if ch.type == channel_type and ch.name.lower() in [identifier.lower(), pretty_name.lower()]:
                return ch
        return None

    # ── Main setup ────────────────────────────────────────────────────────────

    async def execute_setup(self, guild: discord.Guild, bot=None) -> dict:
        """Creates or repairs the full server structure, then populates channels with premium content."""
        start_time = time.monotonic()
        summary = {
            "roles": 0, "categories": 0, "channels": 0,
            "roles_created": 0, "roles_repaired": 0,
            "categories_created": 0, "categories_repaired": 0,
            "channels_created": 0, "channels_repaired": 0,
            "panels_restored": 0,
            "skipped": 0, "failed": 0, "execution_time": 0.0,
        }
        roles_map = {}
        channels_created = {}  # ch_id -> channel object (only newly-created)

        # Step 1: Roles
        for role_id, pretty_name, color, hoist, mentionable, perms in self.ROLES:
            try:
                existing_role_id = await self.db.get_role(guild.id, role_id)
                role = guild.get_role(existing_role_id) if existing_role_id else None
                if not role:
                    role = self.find_existing_role(guild, role_id, pretty_name)
                if not role:
                    log.info(f"[Setup Engine] Creating role: '{pretty_name}'")
                    role = await self.request_with_retry(
                        guild.create_role,
                        name=pretty_name, color=color, hoist=hoist,
                        mentionable=mentionable, permissions=perms,
                        reason="Veyra Enterprise Auto Setup",
                    )
                    summary["roles_created"] += 1
                    summary["roles"] += 1
                else:
                    log.info(f"[Setup Engine] Repairing role: '{role.name}'")
                    await self.request_with_retry(
                        role.edit,
                        name=pretty_name, color=color, hoist=hoist,
                        mentionable=mentionable, permissions=perms,
                        reason="Veyra Enterprise Repair",
                    )
                    summary["roles_repaired"] += 1
                await self.db.register_role(guild.id, role_id, role.id)
                roles_map[role_id] = role
            except Exception as e:
                log.error(f"[Setup Engine] Error managing role '{pretty_name}': {e}")

        # Step 1b: Role hierarchy
        try:
            bot_member = guild.me
            if bot_member:
                positions = {}
                pos = 1
                for role_id, _, _, _, _, _ in reversed(self.ROLES):
                    role = roles_map.get(role_id)
                    if role and role < bot_member.top_role and role.id != guild.default_role.id:
                        positions[role] = pos
                        pos += 1
                if positions:
                    await self.request_with_retry(guild.edit_role_positions, positions)
        except Exception as e:
            log.warning(f"[Setup Engine] Could not arrange role positions: {e}")

        # Step 2: Categories
        categories_map = {}
        for cat_id, cat_pretty in self.CATEGORIES.items():
            try:
                existing_cat_id = await self.db.get_channel(guild.id, f"category_{cat_id}")
                category = guild.get_channel(existing_cat_id) if existing_cat_id else None
                if not category:
                    category = self.find_existing_category(guild, cat_id, cat_pretty)

                overrides = self._category_overwrites(guild, cat_id, roles_map)
                validated = self.validate_overwrites(guild, overrides)

                if not category:
                    log.info(f"[Setup Engine] Creating category: '{cat_pretty}'")
                    create_kwargs = {"name": cat_pretty, "reason": "Veyra Enterprise Auto Setup"}
                    if validated:
                        create_kwargs["overwrites"] = validated
                    category = await self.request_with_retry(guild.create_category, **create_kwargs)
                    summary["categories_created"] += 1
                    summary["categories"] += 1
                else:
                    log.info(f"[Setup Engine] Repairing category: '{category.name}'")
                    if validated:
                        for target, ow in validated.items():
                            await self.request_with_retry(category.set_permissions, target, overwrite=ow)
                    summary["categories_repaired"] += 1

                await self.db.register_channel(guild.id, f"category_{cat_id}", category.id)
                categories_map[cat_id] = category
            except Exception as e:
                log.error(f"[Setup Engine] Error managing category '{cat_pretty}': {e}")

        # Step 3: Channels
        for cat_id, category in categories_map.items():
            if not category:
                continue
            for ch_id, ch_pretty, topic, ch_type, slowmode in self.CHANNELS.get(cat_id, []):
                try:
                    existing_ch_id = await self.db.get_channel(guild.id, ch_id)
                    channel = guild.get_channel(existing_ch_id) if existing_ch_id else None
                    if not channel:
                        channel = self.find_existing_channel(guild, category, ch_id, ch_pretty, ch_type)

                    overrides = self._channel_overwrites(guild, cat_id, ch_id, roles_map)
                    validated = self.validate_overwrites(guild, overrides)

                    is_new = channel is None
                    if is_new:
                        log.info(f"[Setup Engine] Creating channel '{ch_pretty}'")
                        create_kwargs = {
                            "name": ch_pretty,
                            "category": category,
                            "reason": "Veyra Enterprise Auto Setup",
                        }
                        if topic and ch_type == discord.ChannelType.text:
                            create_kwargs["topic"] = topic
                        if slowmode > 0:
                            create_kwargs["slowmode_delay"] = slowmode
                        if validated:
                            create_kwargs["overwrites"] = validated
                        if ch_type == discord.ChannelType.text:
                            channel = await self.request_with_retry(guild.create_text_channel, **create_kwargs)
                        elif ch_type == discord.ChannelType.voice:
                            create_kwargs.pop("topic", None)
                            channel = await self.request_with_retry(guild.create_voice_channel, **create_kwargs)
                        summary["channels_created"] += 1
                        summary["channels"] += 1
                    else:
                        log.info(f"[Setup Engine] Repairing channel: '{channel.name}'")
                        edit_kwargs = {"category": category, "reason": "Veyra Enterprise Repair"}
                        if topic and hasattr(channel, "topic"):
                            edit_kwargs["topic"] = topic
                        if slowmode > 0 and hasattr(channel, "slowmode_delay"):
                            edit_kwargs["slowmode_delay"] = slowmode
                        await self.request_with_retry(channel.edit, **edit_kwargs)
                        if validated:
                            for target, ow in validated.items():
                                await self.request_with_retry(channel.set_permissions, target, overwrite=ow)
                        summary["channels_repaired"] += 1

                    await self.db.register_channel(guild.id, ch_id, channel.id, category.id)
                    if ch_type == discord.ChannelType.text and is_new:
                        channels_created[ch_id] = channel

                except Exception as e:
                    log.error(f"[Setup Engine] Error managing channel '{ch_pretty}': {e}")

        await self.db.set_guild_setup_status(guild.id, "complete")

        # Step 4: Auto-seed module settings
        if bot:
            await self._seed_module_settings(guild, bot, roles_map, channels_created)

        # Step 5: Populate new text channels with premium content + track panels
        if channels_created and bot:
            panels_restored = await self._send_channel_content(guild, bot, channels_created, roles_map)
            summary["panels_restored"] += panels_restored

        # Step 6: Restore and repair panels in all channels (new + existing).
        # _restore_panels routes every panel through _slot_send_or_edit, which
        # edits stale embeds in place, skips up-to-date ones, and sends new
        # messages only when no matching slot signature is found in history.
        if bot:
            additional = await self._restore_panels(guild, bot, roles_map)
            summary["panels_restored"] += additional

        # Step 7: Audit and repair all non-panel content slots in every channel.
        # Covers rules, FAQ, announcements, guides, and all other content slots.
        # Edits stale embeds in place; never duplicates existing up-to-date content.
        if bot:
            await self._audit_all_channel_content(guild, bot, roles_map)

        summary["execution_time"] = round(time.monotonic() - start_time, 2)
        return summary

    # ── Dedicated repair ──────────────────────────────────────────────────────

    async def execute_repair(self, guild: discord.Guild, bot=None) -> dict:
        """
        Full repair pass: fixes roles, categories, channels, permissions, topics,
        restores all panels, and repairs broken DB records. Returns a detailed report.
        """
        start_time = time.monotonic()
        report = {
            "roles_created": 0,
            "roles_repaired": 0,
            "categories_created": 0,
            "categories_repaired": 0,
            "channels_created": 0,
            "channels_repaired": 0,
            "panels_restored": 0,
            "messages_recreated": 0,
            "topics_updated": 0,
            "permissions_fixed": 0,
            "roles_fixed": 0,
            "db_records_fixed": 0,
            "db_healed": 0,
            "content_sent": 0,
            "content_edited": 0,
            "content_skipped": 0,
            "skipped": 0,
            "failed": 0,
            "issues_found": [],
            "issues_fixed": [],
            "execution_time": 0.0,
        }

        roles_map = {}

        # ── Roles ─────────────────────────────────────────────────────────────
        for role_id, pretty_name, color, hoist, mentionable, perms in self.ROLES:
            try:
                existing_role_id = await self.db.get_role(guild.id, role_id)
                role = guild.get_role(existing_role_id) if existing_role_id else None

                if not role:
                    # DB record stale — try to find by name
                    role = self.find_existing_role(guild, role_id, pretty_name)
                    if role:
                        report["db_records_fixed"] += 1
                        report["issues_found"].append(f"Stale DB ID for role `{pretty_name}`")
                        report["issues_fixed"].append(f"Re-linked role `{pretty_name}` → {role.id}")

                if not role:
                    log.info(f"[Repair] Creating missing role: '{pretty_name}'")
                    role = await self.request_with_retry(
                        guild.create_role,
                        name=pretty_name, color=color, hoist=hoist,
                        mentionable=mentionable, permissions=perms,
                        reason="Veyra Enterprise Repair",
                    )
                    report["roles_created"] += 1
                    report["issues_found"].append(f"Missing role `{pretty_name}`")
                    report["issues_fixed"].append(f"Created role `{pretty_name}`")
                else:
                    needs_fix = (
                        role.name != pretty_name or
                        role.color != color or
                        role.hoist != hoist or
                        role.mentionable != mentionable or
                        role.permissions != perms
                    )
                    await self.request_with_retry(
                        role.edit,
                        name=pretty_name, color=color, hoist=hoist,
                        mentionable=mentionable, permissions=perms,
                        reason="Veyra Enterprise Repair",
                    )
                    report["roles_repaired"] += 1
                    if needs_fix:
                        report["roles_fixed"] += 1

                await self.db.register_role(guild.id, role_id, role.id)
                roles_map[role_id] = role
            except Exception as e:
                log.error(f"[Repair] Error managing role '{pretty_name}': {e}")
                report["issues_found"].append(f"Error repairing role `{pretty_name}`: {e}")
                report["failed"] += 1

        # Role hierarchy
        try:
            bot_member = guild.me
            if bot_member:
                positions = {}
                pos = 1
                for role_id, _, _, _, _, _ in reversed(self.ROLES):
                    role = roles_map.get(role_id)
                    if role and role < bot_member.top_role and role.id != guild.default_role.id:
                        positions[role] = pos
                        pos += 1
                if positions:
                    await self.request_with_retry(guild.edit_role_positions, positions)
        except Exception as e:
            log.warning(f"[Repair] Could not arrange role positions: {e}")

        # ── Categories ────────────────────────────────────────────────────────
        categories_map = {}
        for cat_id, cat_pretty in self.CATEGORIES.items():
            try:
                existing_cat_id = await self.db.get_channel(guild.id, f"category_{cat_id}")
                category = guild.get_channel(existing_cat_id) if existing_cat_id else None

                if not category:
                    category = self.find_existing_category(guild, cat_id, cat_pretty)
                    if category:
                        report["db_records_fixed"] += 1
                        report["issues_found"].append(f"Stale DB ID for category `{cat_pretty}`")
                        report["issues_fixed"].append(f"Re-linked category `{cat_pretty}` → {category.id}")

                overrides = self._category_overwrites(guild, cat_id, roles_map)
                validated = self.validate_overwrites(guild, overrides)

                if not category:
                    log.info(f"[Repair] Creating missing category: '{cat_pretty}'")
                    create_kwargs = {"name": cat_pretty, "reason": "Veyra Enterprise Repair"}
                    if validated:
                        create_kwargs["overwrites"] = validated
                    category = await self.request_with_retry(guild.create_category, **create_kwargs)
                    report["categories_created"] += 1
                    report["issues_found"].append(f"Missing category `{cat_pretty}`")
                    report["issues_fixed"].append(f"Created category `{cat_pretty}`")
                else:
                    if category.name != cat_pretty:
                        await self.request_with_retry(
                            category.edit, name=cat_pretty, reason="Veyra Enterprise Repair"
                        )
                        report["issues_found"].append(f"Wrong name: category `{category.name}` → `{cat_pretty}`")
                        report["issues_fixed"].append(f"Renamed category to `{cat_pretty}`")
                    if validated:
                        for target, ow in validated.items():
                            await self.request_with_retry(category.set_permissions, target, overwrite=ow)
                        report["permissions_fixed"] += len(validated)
                    report["categories_repaired"] += 1

                await self.db.register_channel(guild.id, f"category_{cat_id}", category.id)
                categories_map[cat_id] = category
            except Exception as e:
                log.error(f"[Repair] Error managing category '{cat_pretty}': {e}")
                report["issues_found"].append(f"Error repairing category `{cat_pretty}`: {e}")
                report["failed"] += 1

        # ── Channels ──────────────────────────────────────────────────────────
        channels_all = {}  # all text channels after repair
        for cat_id, category in categories_map.items():
            if not category:
                continue
            for ch_id, ch_pretty, topic, ch_type, slowmode in self.CHANNELS.get(cat_id, []):
                try:
                    existing_ch_id = await self.db.get_channel(guild.id, ch_id)
                    channel = guild.get_channel(existing_ch_id) if existing_ch_id else None

                    if not channel:
                        channel = self.find_existing_channel(guild, category, ch_id, ch_pretty, ch_type)
                        if channel:
                            report["db_records_fixed"] += 1
                            report["issues_found"].append(f"Stale DB ID for channel `{ch_pretty}`")
                            report["issues_fixed"].append(f"Re-linked channel `{ch_pretty}` → {channel.id}")

                    overrides = self._channel_overwrites(guild, cat_id, ch_id, roles_map)
                    validated = self.validate_overwrites(guild, overrides)

                    if not channel:
                        log.info(f"[Repair] Creating missing channel '{ch_pretty}'")
                        create_kwargs = {
                            "name": ch_pretty,
                            "category": category,
                            "reason": "Veyra Enterprise Repair",
                        }
                        if topic and ch_type == discord.ChannelType.text:
                            create_kwargs["topic"] = topic
                        if slowmode > 0:
                            create_kwargs["slowmode_delay"] = slowmode
                        if validated:
                            create_kwargs["overwrites"] = validated
                        if ch_type == discord.ChannelType.text:
                            channel = await self.request_with_retry(guild.create_text_channel, **create_kwargs)
                        elif ch_type == discord.ChannelType.voice:
                            create_kwargs.pop("topic", None)
                            channel = await self.request_with_retry(guild.create_voice_channel, **create_kwargs)
                        report["channels_created"] += 1
                        report["issues_found"].append(f"Missing channel `{ch_pretty}`")
                        report["issues_fixed"].append(f"Created channel `{ch_pretty}`")
                    else:
                        edit_kwargs = {"category": category, "reason": "Veyra Enterprise Repair"}
                        topic_changed = False
                        if topic and hasattr(channel, "topic"):
                            current_topic = channel.topic or ""
                            if current_topic != topic:
                                topic_changed = True
                            edit_kwargs["topic"] = topic
                        if slowmode > 0 and hasattr(channel, "slowmode_delay"):
                            edit_kwargs["slowmode_delay"] = slowmode
                        await self.request_with_retry(channel.edit, **edit_kwargs)
                        if topic_changed:
                            report["topics_updated"] += 1
                        if validated:
                            for target, ow in validated.items():
                                await self.request_with_retry(channel.set_permissions, target, overwrite=ow)
                            report["permissions_fixed"] += len(validated)
                        report["channels_repaired"] += 1

                    await self.db.register_channel(guild.id, ch_id, channel.id, category.id)
                    if ch_type == discord.ChannelType.text:
                        channels_all[ch_id] = channel

                except Exception as e:
                    log.error(f"[Repair] Error managing channel '{ch_pretty}': {e}")
                    report["issues_found"].append(f"Error repairing channel `{ch_pretty}`: {e}")
                    report["failed"] += 1

        await self.db.set_guild_setup_status(guild.id, "complete")
        await self.db.update_last_repaired(guild.id)

        # ── Re-seed module settings ───────────────────────────────────────────
        if bot:
            await self._seed_module_settings(guild, bot, roles_map, channels_all)

        # ── Database self-healing ─────────────────────────────────────────────
        healed = await self._db_self_heal(guild)
        report["db_healed"] = healed
        if healed:
            report["issues_fixed"].append(f"DB self-heal: {healed} record(s) corrected")

        # ── Fix category ordering ─────────────────────────────────────────────
        await self._fix_category_order(guild, categories_map)

        # ── Restore ALL panels (including existing channels) ──────────────────
        if bot:
            restored = await self._restore_panels(guild, bot, roles_map)
            report["panels_restored"] = restored
            if restored:
                report["issues_fixed"].append(f"Restored {restored} missing panel(s)")

        # ── Full channel content audit (recreate missing embeds) ─────────────
        if bot:
            recreated = await self._audit_all_channel_content(guild, bot, roles_map)
            report["messages_recreated"] = recreated
            if recreated:
                report["issues_fixed"].append(f"Recreated {recreated} missing channel message(s)")

        report["execution_time"] = round(time.monotonic() - start_time, 2)
        log.info(
            f"[Repair] Guild {guild.id} — "
            f"created: roles={report['roles_created']} cats={report['categories_created']} chs={report['channels_created']} "
            f"repaired: roles={report['roles_repaired']} cats={report['categories_repaired']} chs={report['channels_repaired']} "
            f"roles_fixed={report['roles_fixed']} topics={report['topics_updated']} "
            f"perms={report['permissions_fixed']} panels={report['panels_restored']} "
            f"msgs={report['messages_recreated']} db_healed={report['db_healed']} "
            f"failed={report['failed']} time={report['execution_time']}s"
        )
        return report

    # ── Reset ─────────────────────────────────────────────────────────────────

    async def execute_reset(self, guild: discord.Guild) -> dict:
        """
        Deletes every channel, category, thread, and role created by Veyra.
        Clears all Veyra database records for the guild.
        Removes both tracked items and any unregistered orphaned Veyra objects.
        Never deletes @everyone, the bot's own role, or roles positioned above the bot.
        """
        start_time = time.monotonic()
        summary = {
            "channels_deleted": 0,
            "threads_deleted": 0,
            "categories_deleted": 0,
            "roles_deleted": 0,
            "db_records_cleared": 0,
            "skipped": 0,
            "errors": [],
            "execution_time": 0.0,
        }

        # Define Veyra standard object names (case-insensitive sets)
        standard_category_names_lower = {name.lower() for name in self.CATEGORIES.values()}

        standard_channel_names_lower = set()
        for cat_id, ch_list in self.CHANNELS.items():
            for ch_id, ch_pretty, _, _, _ in ch_list:
                standard_channel_names_lower.add(ch_pretty.lower())
        extra_log_channels = {"ticket-logs", "join-logs", "security-logs", "voice-logs", "audit-logs", "bot-logs"}
        for ch_name in extra_log_channels:
            standard_channel_names_lower.add(ch_name.lower())

        standard_role_names_lower = {pretty_name.lower() for _, pretty_name, _, _, _, _ in self.ROLES}
        standard_role_names_lower.add("verified")
        standard_role_names_lower.add("birthday")
        standard_role_names_lower.add("🎂・birthday")

        # Tracked channels/categories from DB
        tracked_channel_ids = set()
        tracked_category_ids = set()
        try:
            db_channels = await self.db.get_all_channels(guild.id)
            for purpose, ch_id, cat_id in db_channels:
                if purpose.startswith("category_"):
                    tracked_category_ids.add(ch_id)
                else:
                    tracked_channel_ids.add(ch_id)
        except Exception as e:
            log.warning(f"[Reset] Could not get tracked channels from DB: {e}")

        # Tracked roles from DB
        tracked_role_ids = set()
        try:
            db_roles = await self.db.get_all_roles(guild.id)
            for role_type, role_id in db_roles:
                tracked_role_ids.add(role_id)
        except Exception as e:
            log.warning(f"[Reset] Could not get tracked roles from DB: {e}")

        # Classify guild channels into categories and other channels
        categories_to_delete = []
        channels_to_delete = []

        for ch in guild.channels:
            if isinstance(ch, discord.CategoryChannel):
                if ch.id in tracked_category_ids or ch.name.lower() in standard_category_names_lower:
                    categories_to_delete.append(ch)
            else:
                is_ticket = ch.name.lower().startswith("ticket-")
                if (ch.id in tracked_channel_ids or
                    ch.name.lower() in standard_channel_names_lower or
                    is_ticket):
                    channels_to_delete.append(ch)

        # Filter guild roles that should be deleted
        roles_to_delete = []
        bot_top_position = guild.me.top_role.position if guild.me else 0

        for role in guild.roles:
            if role.id == guild.default_role.id:
                continue

            is_candidate = (
                role.id in tracked_role_ids or
                role.name.lower() in standard_role_names_lower
            )

            if is_candidate:
                if role.managed:
                    log.warning(f"[Reset] Skipping managed/bot role '{role.name}' — will not delete.")
                    summary["skipped"] += 1
                    continue
                if role.position >= bot_top_position:
                    log.warning(f"[Reset] Skipping role '{role.name}' — positioned at or above bot's top role.")
                    summary["skipped"] += 1
                    continue
                roles_to_delete.append(role)

        # Delete active threads inside the channels to be deleted
        for channel in channels_to_delete:
            if hasattr(channel, "threads"):
                for thread in list(channel.threads):
                    try:
                        await self.request_with_retry(thread.delete, reason="Veyra Enterprise Reset")
                        summary["threads_deleted"] += 1
                        await asyncio.sleep(0.1)
                    except discord.NotFound:
                        pass
                    except Exception as e:
                        summary["errors"].append(f"Could not delete thread {thread.name} (id={thread.id}): {e}")

        # Delete channels
        for channel in channels_to_delete:
            try:
                await self.request_with_retry(channel.delete, reason="Veyra Enterprise Reset")
                summary["channels_deleted"] += 1
                await asyncio.sleep(0.1)
            except discord.NotFound:
                pass
            except Exception as e:
                summary["errors"].append(f"Could not delete channel {channel.name} (id={channel.id}): {e}")

        # Delete categories
        for cat in categories_to_delete:
            try:
                await self.request_with_retry(cat.delete, reason="Veyra Enterprise Reset")
                summary["categories_deleted"] += 1
                await asyncio.sleep(0.1)
            except discord.NotFound:
                pass
            except Exception as e:
                summary["errors"].append(f"Could not delete category {cat.name} (id={cat.id}): {e}")

        # Delete roles
        for role in roles_to_delete:
            try:
                await self.request_with_retry(role.delete, reason="Veyra Enterprise Reset")
                summary["roles_deleted"] += 1
                await asyncio.sleep(0.1)
            except discord.NotFound:
                pass
            except Exception as e:
                summary["errors"].append(f"Could not delete role {role.name} (id={role.id}): {e}")

        # Clear all DB records for this guild and return total cleared count
        try:
            db_cleared = await self.db.delete_all_guild_data(guild.id)
            summary["db_records_cleared"] = db_cleared
        except Exception as e:
            log.error(f"[Reset] Failed to clear DB records: {e}")
            summary["errors"].append(f"Database reset error: {e}")

        summary["execution_time"] = round(time.monotonic() - start_time, 2)
        log.info(
            f"[Reset] Guild {guild.id} fully reset — "
            f"channels={summary['channels_deleted']} threads={summary['threads_deleted']} "
            f"categories={summary['categories_deleted']} roles={summary['roles_deleted']} "
            f"skipped={summary['skipped']} errors={len(summary['errors'])} "
            f"time={summary['execution_time']}s"
        )
        return summary

    # ── Rebuild ───────────────────────────────────────────────────────────────

    async def execute_rebuild(self, guild: discord.Guild, bot=None) -> dict:
        """
        Diff the server against the Veyra default structure, then create/repair/fix
        everything found to be missing or broken. Returns a rich diff + fix report.

        Categories:
          missing  → create
          broken   → repair
          wrong permissions → fix
          wrong topic       → fix
          wrong panel       → repost
          wrong role hierarchy → fix
        """
        start_time = time.monotonic()

        diff = {
            "roles_missing": [],
            "roles_broken": [],
            "categories_missing": [],
            "categories_broken": [],
            "channels_missing": [],
            "channels_wrong_topic": [],
            "panels_missing": [],
            "hierarchy_wrong": False,
            "db_stale": 0,
        }

        # ── Phase 1: Diff scan (read-only) ────────────────────────────────────

        # Roles diff
        for role_id, pretty_name, color, hoist, mentionable, perms in self.ROLES:
            existing_id = await self.db.get_role(guild.id, role_id)
            role = guild.get_role(existing_id) if existing_id else None
            if not role:
                role = self.find_existing_role(guild, role_id, pretty_name)
                if role:
                    diff["db_stale"] += 1
            if not role:
                diff["roles_missing"].append(pretty_name)
                log.info(f"[Rebuild Scan] Missing role: '{pretty_name}'")
            else:
                if role.name != pretty_name or role.permissions != perms:
                    diff["roles_broken"].append(pretty_name)
                    log.info(f"[Rebuild Scan] Broken role: '{role.name}' (wrong name/perms)")

        # Categories diff
        for cat_id, cat_pretty in self.CATEGORIES.items():
            existing_id = await self.db.get_channel(guild.id, f"category_{cat_id}")
            category = guild.get_channel(existing_id) if existing_id else None
            if not category:
                category = self.find_existing_category(guild, cat_id, cat_pretty)
                if category:
                    diff["db_stale"] += 1
            if not category:
                diff["categories_missing"].append(cat_pretty)
                log.info(f"[Rebuild Scan] Missing category: '{cat_pretty}'")
            else:
                if category.name != cat_pretty:
                    diff["categories_broken"].append(cat_pretty)
                    log.info(f"[Rebuild Scan] Broken category: '{category.name}' (wrong name)")

        # Channels diff
        for cat_id, ch_list in self.CHANNELS.items():
            for ch_id, ch_pretty, expected_topic, ch_type, slowmode in ch_list:
                existing_id = await self.db.get_channel(guild.id, ch_id)
                channel = guild.get_channel(existing_id) if existing_id else None
                if not channel:
                    existing_cat_id = await self.db.get_channel(guild.id, f"category_{cat_id}")
                    category = guild.get_channel(existing_cat_id) if existing_cat_id else None
                    channel = self.find_existing_channel(guild, category, ch_id, ch_pretty, ch_type)
                    if channel:
                        diff["db_stale"] += 1
                if not channel:
                    diff["channels_missing"].append(ch_pretty)
                    log.info(f"[Rebuild Scan] Missing channel: '{ch_pretty}'")
                elif ch_type == discord.ChannelType.text and expected_topic:
                    current_topic = getattr(channel, "topic", None) or ""
                    if current_topic != expected_topic:
                        diff["channels_wrong_topic"].append(ch_pretty)
                        log.info(f"[Rebuild Scan] Wrong topic in '{ch_pretty}'")

        # Panels diff
        panel_targets = {
            "verification": "verification",
            "tickets":      "tickets",
            "suggestions":  "suggestions",
            "welcome":      "general",
        }
        for panel_type, ch_key in panel_targets.items():
            ch_id = await self.db.get_channel(guild.id, ch_key)
            if not ch_id:
                continue
            channel = guild.get_channel(ch_id)
            if not channel:
                continue
            panel_record = await self.db.get_panel(guild.id, panel_type)
            if not panel_record:
                diff["panels_missing"].append(panel_type)
                log.info(f"[Rebuild Scan] Missing panel: '{panel_type}'")
            else:
                _, msg_id = panel_record
                try:
                    await channel.fetch_message(msg_id)
                except (discord.NotFound, discord.HTTPException):
                    diff["panels_missing"].append(panel_type)
                    log.info(f"[Rebuild Scan] Deleted panel message: '{panel_type}'")

        # Role hierarchy diff
        if guild.me:
            bot_pos = guild.me.top_role.position
            prev_pos = None
            for role_id, _, _, _, _, _ in self.ROLES:
                eid = await self.db.get_role(guild.id, role_id)
                r = guild.get_role(eid) if eid else None
                if r and r.position < bot_pos:
                    if prev_pos is not None and r.position > prev_pos:
                        diff["hierarchy_wrong"] = True
                        log.info(f"[Rebuild Scan] Role hierarchy out of order at '{r.name}'")
                        break
                    prev_pos = r.position

        total_issues = (
            len(diff["roles_missing"]) + len(diff["roles_broken"]) +
            len(diff["categories_missing"]) + len(diff["categories_broken"]) +
            len(diff["channels_missing"]) + len(diff["channels_wrong_topic"]) +
            len(diff["panels_missing"]) + (1 if diff["hierarchy_wrong"] else 0)
        )
        log.info(
            f"[Rebuild] Guild {guild.id} scan complete — "
            f"{total_issues} issue(s) found. Running repair pass."
        )

        # ── Phase 2: Fix everything found ─────────────────────────────────────
        repair_report = await self.execute_repair(guild, bot)

        report = {
            **repair_report,
            "diff": diff,
            "total_issues_found": total_issues,
            "execution_time": round(time.monotonic() - start_time, 2),
        }

        log.info(
            f"[Rebuild] Guild {guild.id} complete — "
            f"issues_found={total_issues} "
            f"created: roles={repair_report['roles_created']} cats={repair_report['categories_created']} "
            f"chs={repair_report['channels_created']} "
            f"repaired: roles={repair_report['roles_repaired']} cats={repair_report['categories_repaired']} "
            f"chs={repair_report['channels_repaired']} "
            f"panels={repair_report['panels_restored']} failed={repair_report['failed']} "
            f"time={report['execution_time']}s"
        )
        return report

    # ── Startup validation ────────────────────────────────────────────────────

    async def run_startup_validation(self, guild: discord.Guild) -> dict:
        """
        Validates the guild's infrastructure state at startup.
        Logs any missing items but does NOT crash or auto-repair.
        Returns a dict with validation results for the health report.
        """
        issues = []
        ok_count = 0

        # Check roles
        roles = await self.db.get_all_roles(guild.id)
        for role_type, role_id in roles:
            role = guild.get_role(role_id)
            if not role:
                issues.append(f"Missing role [{role_type}] (id={role_id})")
                log.warning(f"[Startup Validation] Guild {guild.id}: Missing role '{role_type}' (id={role_id})")
            else:
                ok_count += 1

        # Check channels
        channels = await self.db.get_all_channels(guild.id)
        for purpose, ch_id, cat_id in channels:
            channel = guild.get_channel(ch_id)
            if not channel:
                issues.append(f"Missing channel [{purpose}] (id={ch_id})")
                log.warning(f"[Startup Validation] Guild {guild.id}: Missing channel '{purpose}' (id={ch_id})")
            else:
                ok_count += 1

        # Check panels
        for panel_type in self.PANEL_TYPES:
            panel = await self.db.get_panel(guild.id, panel_type)
            if panel:
                ch_id, msg_id = panel
                ch = guild.get_channel(ch_id)
                if not ch:
                    issues.append(f"Panel [{panel_type}] channel missing (id={ch_id})")
                    log.warning(f"[Startup Validation] Guild {guild.id}: Panel '{panel_type}' channel missing.")

        if issues:
            log.warning(
                f"[Startup Validation] Guild {guild.id}: {len(issues)} issue(s) found. "
                f"Run /repair to resolve. Issues: {issues}"
            )
        else:
            log.info(f"[Startup Validation] Guild {guild.id}: All {ok_count} tracked items present. ✓")

        return {"ok": ok_count, "issues": issues}

    # ── DB self-healing ───────────────────────────────────────────────────────

    async def _db_self_heal(self, guild: discord.Guild) -> int:
        """
        Removes stale DB records whose Discord objects no longer exist.
        Re-links records where the Discord object exists but the stored ID is wrong.
        Returns total number of records corrected.
        """
        healed = 0

        # ── Roles ─────────────────────────────────────────────────────────────
        roles = await self.db.get_all_roles(guild.id)
        for role_type, role_id in roles:
            if guild.get_role(role_id):
                continue
            # Stale — try to find by name
            found = None
            for r_id, pretty, _, _, _, _ in self.ROLES:
                if r_id == role_type:
                    found = self.find_existing_role(guild, r_id, pretty)
                    break
            if found:
                await self.db.register_role(guild.id, role_type, found.id)
                log.info(f"[DB Self-Heal] Re-linked role '{role_type}' → {found.id}")
            else:
                await self.db.db.execute(
                    "DELETE FROM veyra_roles WHERE guild_id=? AND role_type=?",
                    (guild.id, role_type)
                )
                await self.db.db.commit()
                log.info(f"[DB Self-Heal] Removed stale role record '{role_type}'")
            healed += 1

        # ── Channels ──────────────────────────────────────────────────────────
        channels = await self.db.get_all_channels(guild.id)
        for purpose, ch_id, cat_id in channels:
            if guild.get_channel(ch_id):
                continue
            # Stale record — try to find by name
            if purpose.startswith("category_"):
                cat_key = purpose[len("category_"):]
                pretty = self.CATEGORIES.get(cat_key)
                if pretty:
                    existing = self.find_existing_category(guild, cat_key, pretty)
                    if existing:
                        await self.db.register_channel(guild.id, purpose, existing.id)
                        log.info(f"[DB Self-Heal] Re-linked category '{purpose}' → {existing.id}")
                        healed += 1
                        continue
            else:
                for cat_id_key, ch_list in self.CHANNELS.items():
                    for c_id, c_pretty, _, c_type, _ in ch_list:
                        if c_id == purpose:
                            cat_ch_id = await self.db.get_channel(guild.id, f"category_{cat_id_key}")
                            cat = guild.get_channel(cat_ch_id) if cat_ch_id else None
                            existing = self.find_existing_channel(guild, cat, c_id, c_pretty, c_type)
                            if existing:
                                await self.db.register_channel(
                                    guild.id, purpose, existing.id, cat.id if cat else None
                                )
                                log.info(f"[DB Self-Heal] Re-linked channel '{purpose}' → {existing.id}")
                                healed += 1
                            break

        # ── Panels ────────────────────────────────────────────────────────────
        for panel_type in self.PANEL_TYPES:
            panel = await self.db.get_panel(guild.id, panel_type)
            if panel:
                p_ch_id, _ = panel
                if not guild.get_channel(p_ch_id):
                    await self.db.clear_panel(guild.id, panel_type)
                    log.info(f"[DB Self-Heal] Cleared orphaned panel record '{panel_type}'")
                    healed += 1

        return healed

    # ── Category ordering ─────────────────────────────────────────────────────

    async def _fix_category_order(self, guild: discord.Guild, categories_map: dict) -> bool:
        """
        Sets category positions to match the CATEGORIES definition order.
        Also sorts channels within each category to match CHANNELS definition order.
        Returns True if any adjustments were attempted.
        """
        adjusted = False
        category_keys = list(self.CATEGORIES.keys())

        # ── Category positions ─────────────────────────────────────────────────
        try:
            positions = {}
            for idx, cat_id in enumerate(category_keys):
                cat = categories_map.get(cat_id)
                if cat and isinstance(cat, discord.CategoryChannel):
                    positions[cat] = idx
            if positions:
                await self.request_with_retry(guild.edit_channel_positions, positions)
                adjusted = True
        except Exception as e:
            log.warning(f"[Category Order] Could not fix category positions: {e}")

        # ── Channel ordering within each category ──────────────────────────────
        for cat_id, cat in categories_map.items():
            if not cat:
                continue
            ch_list = self.CHANNELS.get(cat_id, [])
            try:
                ch_positions = {}
                for idx, (ch_id, ch_pretty, _, ch_type, _) in enumerate(ch_list):
                    for ch in cat.channels:
                        if ch.name.lower() in [ch_id.lower(), ch_pretty.lower()]:
                            ch_positions[ch] = idx
                            break
                if ch_positions:
                    await self.request_with_retry(guild.edit_channel_positions, ch_positions)
                    adjusted = True
            except Exception as e:
                log.warning(f"[Category Order] Could not order channels in '{cat.name}': {e}")

        return adjusted


    # ── Slot footer helper ────────────────────────────────────────────────────

    def _ft(self, guild_name: str, slot_key: str) -> str:
        """Return a versioned footer string that uniquely identifies a content slot."""
        return f"{guild_name} • #{slot_key} • {CONTENT_VERSION}"

    # ── Smart slot delivery ───────────────────────────────────────────────────

    async def _slot_send_or_edit(
        self,
        channel: discord.TextChannel,
        slot_key: str,
        embeds: list,
        view: discord.ui.View = None,
        limit: int = 60,
    ) -> "discord.Message | None":
        """
        Deliver one content slot (one Discord message, one or more embeds) to a channel.

        Searches channel history (oldest-first) for a bot message whose embed footer
        contains the slot_key signature.
          • Found + current version  → return existing message unchanged (no API call).
          • Found + outdated version → edit the message in place (smart update).
          • Not found                → send a new message.

        Never duplicates. All /repair and /rebuild calls route through here.
        """
        sig     = f"#{slot_key}"
        ver_sig = f"#{slot_key} • {CONTENT_VERSION}"
        found_msg  = None
        is_current = False

        try:
            async for msg in channel.history(limit=limit, oldest_first=True):
                if not msg.author.bot or not msg.embeds:
                    continue
                for emb in msg.embeds:
                    ft = (emb.footer.text or "") if emb.footer else ""
                    if sig in ft:
                        found_msg  = msg
                        is_current = ver_sig in ft
                        break
                if found_msg:
                    break
        except Exception as e:
            log.warning(f"[Slot] History scan error in #{channel.name}: {e}")

        if found_msg:
            if is_current:
                if hasattr(self, "_slot_stats"):
                    self._slot_stats["skipped"] += 1
                return None               # Already up-to-date — no API call needed
            try:
                kw: dict = {"embeds": embeds}
                if view is not None:
                    kw["view"] = view
                await found_msg.edit(**kw)
                log.info(f"[Slot] Edited stale slot '{slot_key}' in #{channel.name}")
                if hasattr(self, "_slot_stats"):
                    self._slot_stats["edited"] += 1
                return found_msg
            except Exception as e:
                log.error(f"[Slot] Edit failed for '{slot_key}' in #{channel.name}: {e}")
                return None

        try:
            kw = {"embeds": embeds}
            if view is not None:
                kw["view"] = view
            msg = await channel.send(**kw)
            log.info(f"[Slot] Sent new slot '{slot_key}' in #{channel.name}")
            if hasattr(self, "_slot_stats"):
                self._slot_stats["sent"] += 1
            return msg
        except Exception as e:
            log.error(f"[Slot] Send failed for '{slot_key}' in #{channel.name}: {e}")
            return None

    # ── Full channel content audit (edit stale / send missing slots) ──────────

    async def _audit_all_channel_content(
        self,
        guild: discord.Guild,
        bot,
        roles_map: dict,
    ) -> int:
        """
        Audits every important channel for its required embed slots.
        Routes through _slot_send_or_edit — edits stale embeds, skips current ones,
        sends missing ones. Never duplicates.
        Returns count of slots touched (sent or edited).
        """
        touched = 0

        async def _run(ch_key: str, handler):
            nonlocal touched
            try:
                stored = await self.db.get_channel(guild.id, ch_key)
                if not stored:
                    return
                ch = guild.get_channel(stored)
                if not ch or not hasattr(ch, "history"):
                    return
                msg = await handler(ch, guild, bot, roles_map)
                if msg:
                    touched += 1
            except Exception as e:
                log.error(f"[Content Audit] Failed for '{ch_key}': {e}")

        handlers = [
            ("rules",          self._content_rules),
            ("announcements",  self._content_announcements),
            ("updates",        self._content_updates),
            ("faq",            self._content_faq),
            ("roles",          self._content_roles),
            ("suggestions",    self._content_suggestions),
            ("tickets",        self._content_tickets),
            ("verification",   self._content_verification),
            ("general",        self._content_general),
            ("support",        self._content_support),
            ("staff-chat",     self._content_staff),
            ("system-status",  self._content_status),
            ("minecraft-news", self._content_minecraft_news),
            ("mod-updates",    self._content_downloads),
            ("giveaways",      self._content_giveaways),
            ("server-chat",    self._content_server_chat),
        ]
        for ch_key, handler in handlers:
            await _run(ch_key, handler)
            await asyncio.sleep(0.3)

        return touched

    # ── Panel restoration ─────────────────────────────────────────────────────

    async def _restore_panels(self, guild: discord.Guild, bot, roles_map: dict) -> int:
        """
        Checks each panel channel. If the stored panel message is missing (deleted
        or never created), re-sends it. Never duplicates an existing panel.
        Returns count of panels restored.
        """
        restored = 0
        panel_targets = {
            "verification": "verification",
            "tickets":      "tickets",
            "suggestions":  "suggestions",
            "welcome":      "general",
        }

        for panel_type, ch_key in panel_targets.items():
            try:
                ch_id = await self.db.get_channel(guild.id, ch_key)
                if not ch_id:
                    continue
                channel = guild.get_channel(ch_id)
                if not channel:
                    continue

                panel_record = await self.db.get_panel(guild.id, panel_type)

                if panel_record:
                    _, msg_id = panel_record
                    try:
                        await channel.fetch_message(msg_id)
                        # Message exists — fall through so _slot_send_or_edit
                        # can edit stale content in place or skip if current.
                    except (discord.NotFound, discord.HTTPException):
                        log.info(f"[Panels] Panel '{panel_type}' message deleted — will restore.")
                        # Clear the stale record so _send_panel sends a fresh message.
                        await self.db.clear_panel(guild.id, panel_type)

                # Always call _send_panel: it routes through _slot_send_or_edit which
                # edits stale embeds in place, skips up-to-date ones (returns None),
                # and sends a new message only when no matching slot is found in history.
                msg = await self._send_panel(panel_type, channel, guild, bot, roles_map)
                if msg:
                    await self.db.register_panel(guild.id, panel_type, channel.id, msg.id)
                    restored += 1
                    log.info(f"[Panels] Updated '{panel_type}' panel in #{channel.name}")

            except Exception as e:
                log.error(f"[Panels] Failed to check/restore panel '{panel_type}': {e}")

        return restored

    async def _send_panel(self, panel_type: str, channel, guild, bot, roles_map) -> "discord.Message | None":
        """Sends a single panel to a channel and returns the message object."""
        try:
            if panel_type == "verification":
                return await self._content_verification(channel, guild, bot, roles_map)
            elif panel_type == "tickets":
                return await self._content_tickets(channel, guild, bot, roles_map)
            elif panel_type == "suggestions":
                return await self._content_suggestions(channel, guild, bot, roles_map)
            elif panel_type == "welcome":
                return await self._content_general(channel, guild, bot, roles_map)
        except Exception as e:
            log.error(f"[Panels] Error sending panel '{panel_type}': {e}")
        return None

    # ── Auto-seed module settings ─────────────────────────────────────────────

    async def _seed_module_settings(self, guild: discord.Guild, bot, roles_map: dict, channels: dict):
        """Auto-saves community and support settings from created infrastructure so
        everything works immediately without manual /community config."""
        try:
            from community.database import CommunityDatabase
            comm_db = CommunityDatabase(bot.db)

            async def _ch(name: str):
                ch = (
                    discord.utils.get(guild.text_channels, name=name)
                    or discord.utils.get(guild.text_channels, name=name.split("・")[-1])
                )
                return ch.id if ch else None

            async def _role(name: str):
                r = discord.utils.get(guild.roles, name=name)
                return r.id if r else None

            settings = await comm_db.get_settings(guild.id)
            updates = {}

            if not settings.get("welcome_channel_id"):
                ch_id = await _ch("💬・general") or await _ch("general")
                if ch_id:
                    updates["welcome_channel_id"] = ch_id

            if not settings.get("suggestion_channel_id"):
                ch_id = await _ch("💡・suggestions") or await _ch("suggestions")
                if ch_id:
                    updates["suggestion_channel_id"] = ch_id

            if not settings.get("verified_role_id"):
                r_id = await _role("✅・Verified") or await _role("Verified")
                if r_id:
                    updates["verified_role_id"] = r_id

            if not settings.get("birthday_channel_id"):
                ch_id = await _ch("📢・announcements") or await _ch("announcements")
                if ch_id:
                    updates["birthday_channel_id"] = ch_id

            if not settings.get("birthday_role_id"):
                r_id = await _role("🎂・Birthday") or await _role("Birthday")
                if r_id:
                    updates["birthday_role_id"] = r_id

            for key, val in updates.items():
                await comm_db.update_setting(guild.id, key, val)

            if updates:
                log.info(f"[Setup Engine] Auto-seeded community settings for guild {guild.id}: {list(updates.keys())}")

        except Exception as e:
            log.warning(f"[Setup Engine] _seed_module_settings failed (non-fatal): {e}")

        try:
            from support.ticket_database import TicketDatabase
            tick_db = TicketDatabase(bot.db)
            row = await tick_db.get_settings(guild.id)
            if not row or not row[1]:
                cat = discord.utils.get(guild.categories, name="🎫・SUPPORT")
                if cat:
                    await tick_db.update_setting(guild.id, "ticket_category_id", cat.id)
            if not row or not row[2]:
                ch = (
                    discord.utils.get(guild.text_channels, name="🎫・ticket-logs")
                    or discord.utils.get(guild.text_channels, name="ticket-logs")
                )
                if ch:
                    await tick_db.update_setting(guild.id, "transcript_channel_id", ch.id)
            if not row or not row[3]:
                r = discord.utils.get(guild.roles, name="⚔️・Moderator") or discord.utils.get(guild.roles, name="Moderator")
                if r:
                    await tick_db.update_setting(guild.id, "staff_role_id", r.id)
            log.info(f"[Setup Engine] Auto-seeded support settings for guild {guild.id}")
        except Exception as e:
            log.warning(f"[Setup Engine] Support settings seed failed (non-fatal): {e}")

    # ── Permission helpers ────────────────────────────────────────────────────

    def _category_overwrites(self, guild, cat_id, roles_map):
        ow = {}
        if cat_id in ("LOGS", "MANAGEMENT", "STAFF"):
            ow[guild.default_role] = discord.PermissionOverwrite(view_channel=False)
            for r_id in ("Founder", "Owner", "Manager", "Administrator", "Moderator"):
                r = roles_map.get(r_id)
                if r:
                    ow[r] = discord.PermissionOverwrite(view_channel=True)
        elif cat_id == "INFORMATION":
            ow[guild.default_role] = discord.PermissionOverwrite(send_messages=False)
        elif cat_id == "SYSTEM":
            ow[guild.default_role] = discord.PermissionOverwrite(view_channel=True)
            for r_id in ("Verified", "Member"):
                r = roles_map.get(r_id)
                if r:
                    ow[r] = discord.PermissionOverwrite(view_channel=False)
        return ow

    def _channel_overwrites(self, guild, cat_id, ch_id, roles_map):
        ow = self._category_overwrites(guild, cat_id, roles_map)
        if ch_id == "verification":
            ow[guild.default_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
            for r_id in ("Verified", "Member"):
                r = roles_map.get(r_id)
                if r:
                    ow[r] = discord.PermissionOverwrite(view_channel=False)
        elif ch_id == "system-status":
            ow[guild.default_role] = discord.PermissionOverwrite(view_channel=True, send_messages=False)
        return ow

    # ── Channel content dispatcher ────────────────────────────────────────────

    async def _send_channel_content(self, guild: discord.Guild, bot, channels: dict, roles_map: dict) -> int:
        """Posts premium embed content to each newly created channel. Returns panel count."""
        panels_sent = 0
        panel_channel_keys = {"verification", "tickets", "suggestions", "general"}
        handlers = {
            "rules":          self._content_rules,
            "announcements":  self._content_announcements,
            "faq":            self._content_faq,
            "roles":          self._content_roles,
            "suggestions":    self._content_suggestions,
            "tickets":        self._content_tickets,
            "verification":   self._content_verification,
            "staff-chat":     self._content_staff,
            "system-status":  self._content_status,
            "general":        self._content_general,
            "support":        self._content_support,
            "minecraft-news": self._content_minecraft_news,
            "mod-updates":    self._content_downloads,
            "updates":        self._content_updates,
            "giveaways":      self._content_giveaways,
            "server-chat":    self._content_server_chat,
        }

        for ch_id, channel in channels.items():
            handler = handlers.get(ch_id)
            if not handler:
                continue
            try:
                msg = await handler(channel, guild, bot, roles_map)
                await asyncio.sleep(0.5)
                if ch_id in panel_channel_keys and msg:
                    panel_type = "welcome" if ch_id == "general" else ch_id
                    await self.db.register_panel(guild.id, panel_type, channel.id, msg.id)
                    panels_sent += 1
            except Exception as e:
                log.error(f"[Setup Engine] Failed to send content to #{ch_id}: {e}")

        return panels_sent

    # ── Content handlers ──────────────────────────────────────────────────────
    # Every handler uses _slot_send_or_edit so /repair and /rebuild edit stale
    # embeds in-place rather than re-sending duplicates.
    # Multi-embed channels send one message per logical section; the last
    # message (the panel / interactive message) is returned for DB tracking.

    async def _content_rules(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        # ── Slot 1: Core Rules ────────────────────────────────────────────────
        e1 = PremiumEmbed(
            title="📜 Server Rules & Community Guidelines",
            description=(
                f"Welcome to **{guild.name}**.\n\n"
                "To ensure a safe, welcoming, and enjoyable experience for every member, "
                "all participants must read and abide by the following rules. "
                "**Ignorance of the rules is not an accepted excuse.**\n\n"
                "These rules apply across **all channels, threads, voice channels, and direct "
                "messages** sent in the context of this server.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for name, val in [
            ("🤝 1. Respect & Conduct",
             "Treat every member with courtesy and professionalism. Harassment, bullying, hate speech, "
             "discrimination, or targeted hostility based on race, gender, religion, nationality, "
             "sexual orientation, or any other characteristic is strictly prohibited and will result "
             "in an immediate ban without warning."),
            ("🚫 2. No Spam or Flooding",
             "Do not send repetitive messages, rapidly spam reactions or emojis, flood channels with "
             "attachments, or use excessive @mentions. Message macros, copy-paste walls, and deliberate "
             "disruption of conversations are all prohibited. Slowmode exists for a reason — respect it."),
            ("🔞 3. Appropriate Content Only",
             "All content — including messages, images, videos, links, usernames, avatars, and statuses — "
             "must be appropriate for a **general (13+) audience**. NSFW, graphic, violent, or offensive "
             "material of any kind is forbidden across all channels and server-context DMs."),
            ("📣 4. No Advertising or Solicitation",
             "Promoting other Discord servers, websites, YouTube channels, products, services, social "
             "media accounts, or personal projects without explicit written approval from a **Manager or "
             "above** is strictly prohibited. Unsolicited DM advertising to members of this server is a "
             "bannable offence."),
            ("📍 5. Use Channels Correctly",
             "Keep discussions relevant to each channel's topic. Read the channel description before "
             "posting. Off-topic content will be deleted without warning. Repeated channel misuse may "
             "result in a warning or temporary mute."),
            ("⛏️ 6. No Cheating or Exploiting",
             "Cheating, exploiting game mechanics, using unauthorized clients or modifications, "
             "duplication glitches, or griefing on the Minecraft server is grounds for an **immediate "
             "permanent ban** from both the game server and this Discord. No exceptions are made."),
            ("📋 7. Follow Discord's Terms of Service",
             "All members must comply with [Discord's Terms of Service](https://discord.com/terms) and "
             "[Community Guidelines](https://discord.com/guidelines). Violations will be actioned "
             "immediately and may be reported to Discord Trust & Safety."),
            ("🛡️ 8. Respect Staff Authority",
             "Staff have the authority to moderate as they see fit. Arguing publicly with decisions, "
             "attempting to undermine staff authority, or evading punishments will result in a permanent "
             "ban. Use the ticket system for all formal disputes — never argue in public channels."),
            ("🔑 9. Account Responsibility",
             "You are fully responsible for all actions taken under your account. Sharing accounts is "
             "discouraged. Ban evasion via alternative accounts will result in all accounts being "
             "permanently banned and may be reported to Discord."),
            ("🔏 10. Privacy & Personal Information",
             "Do not share any member's personal information — real names, addresses, social media, "
             "phone numbers, or any identifying data — without their explicit consent. Doxxing is an "
             "instantly bannable offence and may be reported to law enforcement."),
        ]:
            e1.add_field(name=name, value=val, inline=False)
        e1.set_footer(text=self._ft(guild.name, "rules:main"))

        # ── Slot 2: Punishment Framework ──────────────────────────────────────
        e2 = PremiumEmbed(
            title="⚖️ Punishment Framework",
            description=(
                "Punishments are issued at **staff discretion** based on violation severity, "
                "intent, and prior history. All actions are logged. Repeat offences escalate "
                "automatically across sessions.\n\u200b"
            ),
            color=PremiumEmbed.WARN_COLOR,
        )
        for name, val in [
            ("🟡 Minor Violations",
             "Spam, off-topic posts, mild language, minor channel misuse.\n"
             "> **1st Offence** — Verbal warning\n"
             "> **2nd Offence** — Formal written warning on record\n"
             "> **3rd Offence** — Mute (1–24 hours)\n"
             "> **4th Offence** — Kick from server"),
            ("🟠 Moderate Violations",
             "Repeated disruption, harassment, inappropriate content, unsolicited advertising.\n"
             "> **1st Offence** — Mute (1–7 days)\n"
             "> **2nd Offence** — Kick\n"
             "> **3rd Offence** — Temporary ban (1–30 days)\n"
             "> **4th Offence** — Permanent ban"),
            ("🔴 Severe Violations",
             "Targeted harassment, hate speech, doxxing, severe NSFW content.\n"
             "> **Immediate** — Permanent ban, no prior warnings required"),
            ("⛔ Zero Tolerance — Instant Permanent Ban",
             "The following result in an **immediate, non-negotiable permanent ban**:\n"
             "• Any sexualisation of minors (CSAM)\n"
             "• Doxxing or credible threats of real-world harm\n"
             "• Raid coordination or bot-driven server attacks\n"
             "• Severe cheating or infrastructure exploitation\n"
             "• Active ban evasion (all accounts permanently banned)\n"
             "• Attempting to compromise server security or staff accounts"),
            ("📌 Notes",
             "Staff may skip escalation steps at their discretion based on severity. "
             "Permanent bans are appealable via the ticket system unless explicitly marked *non-negotiable*."),
        ]:
            e2.add_field(name=name, value=val, inline=False)
        e2.set_footer(text=self._ft(guild.name, "rules:punishments"))

        # ── Slot 3: Appeal Process ────────────────────────────────────────────
        e3 = PremiumEmbed(
            title="📩 Appeal Process & Dispute Resolution",
            description=(
                "If you believe a moderation action was applied incorrectly or unfairly, "
                "you have the right to submit a **formal appeal**. "
                "Every appeal is reviewed carefully and impartially by senior staff.\n\u200b"
            ),
            color=PremiumEmbed.SUCCESS_COLOR,
        )
        for name, val in [
            ("📋 How to Submit an Appeal",
             "**1.** Open a ticket in **#tickets** and select the **⚖️ Appeals** department.\n"
             "**2.** Include the following:\n"
             "   — Your Discord username and user ID\n"
             "   — Type of punishment (ban / mute / kick / warn)\n"
             "   — Approximate date and time it was applied\n"
             "   — Your explanation of what happened\n"
             "   — Any supporting evidence\n"
             "**3.** Wait for staff to review — **do not** contact staff directly."),
            ("⏱️ Review Timeline",
             "Appeals are reviewed within **24–72 hours**. Complex cases involving multiple "
             "staff members may take longer. You will be notified of the outcome in your ticket."),
            ("✅ Acceptable Grounds",
             "• The punishment was applied by mistake or with insufficient evidence\n"
             "• The punishment was disproportionate to the offence\n"
             "• You have served the punishment and are genuinely reformed\n"
             "• New evidence has come to light since the original decision"),
            ("❌ Appeals We Cannot Accept",
             "• Zero-tolerance offences (CSAM, doxxing, raid coordination)\n"
             "• Repeated ban evasion attempts\n"
             "• Appeals submitted more than **90 days** after the punishment was applied\n"
             "• Appeals that contain further rule violations"),
            ("⚠️ Important Notice",
             "Attempting to bribe, threaten, harass, or impersonate staff during an appeal "
             "will result in the appeal being immediately dismissed and the punishment made permanent."),
        ]:
            e3.add_field(name=name, value=val, inline=False)
        e3.set_footer(text=self._ft(guild.name, "rules:appeals"))

        # ── Slot 4: Reporting Guide ───────────────────────────────────────────
        e4 = PremiumEmbed(
            title="🚨 Reporting Rule Violations",
            description=(
                "If you witness a member breaking the rules, please report it to staff promptly. "
                "Your reports are essential to maintaining a safe community for everyone.\n\u200b"
            ),
            color=PremiumEmbed.ERROR_COLOR,
        )
        for name, val in [
            ("📋 How to Report a Member",
             "**1.** Open **#tickets** and select **🚨 Player Reports**.\n"
             "**2.** Provide:\n"
             "   — The member's username and Discord ID\n"
             "   — A clear description of the incident\n"
             "   — Timestamp and channel where it occurred\n"
             "   — Screenshots, recordings, or message links as evidence\n"
             "**3.** A staff member will review and take appropriate action."),
            ("📸 Gathering Evidence",
             "Screenshots and screen recordings are the most effective evidence. "
             "Right-click any message → **Copy Message Link** to include a direct reference. "
             "For in-game violations, video recording is strongly recommended."),
            ("🔒 Confidentiality",
             "Reports are handled **privately and confidentially**. "
             "The reported member will not be informed who submitted the report. "
             "Do not publicly accuse members — always report through the ticket system."),
            ("⚠️ False Reports",
             "Fabricating evidence, filing false reports, or misusing the report system to "
             "target members you dislike is a violation of the rules and will result in punishment."),
        ]:
            e4.add_field(name=name, value=val, inline=False)
        e4.set_footer(text=self._ft(guild.name, "rules:reporting"))

        m1 = await self._slot_send_or_edit(channel, "rules:main",        [e1], view=RulesAckView())
        await asyncio.sleep(0.4)
        m2 = await self._slot_send_or_edit(channel, "rules:punishments",  [e2])
        await asyncio.sleep(0.4)
        m3 = await self._slot_send_or_edit(channel, "rules:appeals",      [e3])
        await asyncio.sleep(0.4)
        m4 = await self._slot_send_or_edit(channel, "rules:reporting",    [e4], view=SupportQuickView())
        return m4

    async def _content_announcements(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="📢 Official Announcements",
            description=(
                f"This is the official announcements channel for **{guild.name}**.\n\n"
                "All major news, events, policy changes, and important updates from the "
                "**Veyra staff team** are posted here first.\n\n"
                "🔔 **Enable notifications** for this channel so you never miss critical "
                "information — important news is not duplicated elsewhere.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for n, v in [
            ("📌 What Gets Posted Here",
             "• New features, bot updates, and server improvements\n"
             "• Scheduled maintenance windows and downtime notices\n"
             "• Community events, tournaments, and competitions\n"
             "• Staff team changes and new appointments\n"
             "• Policy updates and rule amendments\n"
             "• Partnership announcements and collaborations"),
            ("💬 Discussion",
             "All discussion about announcements belongs in **#general**. "
             "This channel is **read-only** for all non-staff members — "
             "posts from non-staff will be removed immediately."),
            ("🔔 Enable Notifications",
             "Click the **🔔 bell icon** at the top of this channel. "
             "Choose *All Messages* to be notified of every announcement, "
             "or *Only @mentions* for critical alerts only."),
            ("🔗 Quick Links",
             "📜 Rules → **#rules** • ❓ FAQ → **#faq**\n"
             "💡 Suggestions → **#suggestions** • 🎫 Support → **#tickets**"),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "announcements:welcome"))
        return await self._slot_send_or_edit(channel, "announcements:welcome", [e])

    async def _content_updates(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="🔄 Veyra Enterprise — Patch Notes & Changelog",
            description=(
                f"This channel tracks all incremental changes to **{guild.name}** "
                "and the **Veyra Enterprise** system.\n\n"
                "Entries are posted by staff and the automated changelog system. "
                "For major updates and important community news, see **#announcements**.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for n, v in [
            ("📋 What's Logged Here",
             "• Bot version updates and new command additions\n"
             "• Channel, category, and permission changes\n"
             "• Role hierarchy and configuration adjustments\n"
             "• Infrastructure maintenance windows and repairs\n"
             "• Minor policy clarifications and FAQ additions\n"
             "• Security configuration and VeyraShield updates"),
            ("🏷️ Changelog Entry Format",
             "**[TYPE] Description** — Author • Date\n\n"
             "Entry types:\n"
             "`[ADD]` New feature or channel added\n"
             "`[FIX]` Bug or configuration fix\n"
             "`[CHANGE]` Existing behaviour or setting modified\n"
             "`[REMOVE]` Feature, channel, or role removed\n"
             "`[SECURITY]` Security patch or VeyraShield update\n"
             "`[MAINTENANCE]` Scheduled maintenance entry"),
            ("📢 Major Announcements",
             "Large feature releases, community events, and important news are posted in **#announcements**. "
             "This channel covers incremental changes only."),
            ("📌 Current Version",
             f"**Veyra Enterprise v1.0.0** — Build 100\n"
             f"Server: **{guild.name}** • Environment: Production"),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "updates:changelog"))
        return await self._slot_send_or_edit(channel, "updates:changelog", [e])

    async def _content_faq(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        # ── Slot 1: General & Getting Started (8 questions) ──────────────────
        e1 = PremiumEmbed(
            title="❓ Frequently Asked Questions — General",
            description=(
                f"Answers to the most common questions about **{guild.name}**. "
                "Please check here before opening a support ticket.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for q, a in [
            ("How do I get verified?",
             "Go to **#verification** and click the green **✅ Verify to Enter** button. "
             "The Verified role is granted instantly — no wait time, no forms."),
            ("How do I open a support ticket?",
             "Go to **#tickets** and select your department from the dropdown menu. "
             "A private ticket channel will be created for you immediately."),
            ("How do I get community roles?",
             "Visit **#roles** for a complete guide. The **Verified** role is earned through "
             "verification. Staff roles require an application via the ticket system."),
            ("I've been muted — what do I do?",
             "Review **#rules** to understand which rule was violated. If you believe it was "
             "applied in error, open an **⚖️ Appeals** ticket in **#tickets**."),
            ("How do I appeal a ban?",
             "Open an **⚖️ Appeals** ticket in **#tickets**. Include your username, the ban "
             "reason, and a clear explanation of why you believe it should be lifted."),
            ("How do I report a rule-breaking member?",
             "Open a **🚨 Player Reports** ticket in **#tickets** with the member's username, "
             "a description of what happened, when it occurred, and any evidence you have."),
            ("Where do I submit suggestions?",
             "Use `/suggest <your idea>` in **#suggestions**. The community votes and staff "
             "reviews the highest-rated submissions for implementation."),
            ("How do I apply for a Partnership role?",
             "Open a **🤝 Partnership** ticket in **#tickets** with your server or brand name "
             "and a brief proposal. Management will review your application."),
        ]:
            e1.add_field(name=f"❓ {q}", value=a, inline=False)
        e1.set_footer(text=self._ft(guild.name, "faq:general"))

        # ── Slot 2: Minecraft, Technical & Advanced (7 questions) ─────────────
        e2 = PremiumEmbed(
            title="❓ Frequently Asked Questions — Minecraft & Technical",
            description=(
                "Answers to common Minecraft, bot, and technical questions.\n\u200b"
            ),
            color=0x5D8A3C,
        )
        for q, a in [
            ("How do I join the Minecraft server?",
             "The server IP and version are posted in **#announcements** or **#faq** by staff. "
             "If you cannot find the information, open a **⛏️ Minecraft Support** ticket in **#tickets**."),
            ("I found an in-game bug — how do I report it?",
             "Open a **🐛 Bug Report** ticket in **#tickets**. Include your in-game name, a clear "
             "description of the bug, steps to reproduce it, and any screenshots or recordings."),
            ("My in-game items or progress were lost. What do I do?",
             "Open a **⛏️ Minecraft Support** ticket immediately. Describe exactly what was lost, "
             "when it happened, and what you were doing at the time. Do not log back in until instructed by staff."),
            ("How do I use bot commands?",
             "Use all bot commands in **#commands** to keep other channels clean. "
             "Type `/` in Discord to see the full list of available slash commands."),
            ("The bot is not responding. What's wrong?",
             "Check **#system-status** for known outages. If the bot is shown as online but "
             "still unresponsive, open a **🐛 Bug Report** ticket in **#tickets**."),
            ("How do I enable notifications for a specific channel?",
             "Click the **🔔 bell icon** at the top of the channel. "
             "Choose *All Messages* or *Only @mentions* based on your preference. "
             "You can also right-click the server icon → **Notification Settings**."),
            ("How do I apply to become a staff member?",
             "Open a **📋 Staff Application** ticket in **#tickets** when applications are open. "
             "Staff recruitment periods are announced in **#announcements** with full requirements."),
        ]:
            e2.add_field(name=f"❓ {q}", value=a, inline=False)
        e2.set_footer(text=self._ft(guild.name, "faq:technical"))

        m1 = await self._slot_send_or_edit(channel, "faq:general",   [e1])
        await asyncio.sleep(0.4)
        m2 = await self._slot_send_or_edit(channel, "faq:technical", [e2])
        return m2

    async def _content_roles(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="🎭 Role Hierarchy & Information",
            description=(
                f"**{guild.name}** uses a structured role system to manage permissions and "
                "community recognition. Below is a complete overview of every role, what it "
                "grants, and how to obtain it.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for n, v in [
            ("👑 Ownership",
             "**👑・Founder** — Server founder. Full administrative authority over all systems and staff.\n"
             "**👑・Owner** — Co-owner with administrative access. Participates in all major decisions."),
            ("⚙️ Senior Management",
             "**⚙️・Manager** — Senior staff responsible for server governance, staff management, "
             "and high-level community decisions. Requires sustained dedication and trust from ownership."),
            ("🛡️ Staff Team",
             "**🛡️・Administrator** — Full server administration, infrastructure management, and bot oversight.\n"
             "**⚔️・Moderator** — Community moderation, rule enforcement, and ticket handling.\n"
             "**🤝・Support** — First-line member assistance and general support ticket responses."),
            ("🎨 Skilled & Special Roles",
             "**💻・Developer** — Bot and server development contributors.\n"
             "**👷・Builder** — Server construction, map design, and world building.\n"
             "**📸・Media** — Content creation, video recording, and community promotion.\n"
             "**🤝・Partner** — Trusted partner communities and vetted brand collaborations."),
            ("✅ Community Roles",
             "**✅・Verified** — Verified members with full access to all community channels.\n"
             "**👤・Member** — Base community membership with limited access before verification.\n"
             "**🤖・Bots** — Authorized bot accounts only. Managed by Administrators.\n"
             "**🔇・Muted** — Applied as a moderation action. Removes send permissions."),
            ("📋 How to Earn Roles",
             "• **Verified** → Complete verification in **#verification** (instant)\n"
             "• **Partner** → Apply via a **🤝 Partnership** ticket in **#tickets**\n"
             "• **Media** → Apply via a **📋 Staff Application** ticket when open\n"
             "• **Support / Moderator / Admin** → Apply via **📋 Staff Application** when recruitment is open\n"
             "• **Builder / Developer** → Appointed directly by management based on demonstrated skill"),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "roles:guide"))
        return await self._slot_send_or_edit(channel, "roles:guide", [e])

    async def _content_suggestions(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        # ── Slot 1: Posting guide ─────────────────────────────────────────────
        e1 = PremiumEmbed(
            title="💡 Community Suggestions",
            description=(
                f"Have an idea that would improve **{guild.name}**? We want to hear it!\n\n"
                "This channel is driven entirely by the community. "
                "The most upvoted suggestions are reviewed by staff and considered for implementation.\n\u200b"
            ),
            color=PremiumEmbed.WARN_COLOR,
        )
        for n, v in [
            ("⚡ How to Submit",
             "Use the slash command: `/suggest <your idea>`\n"
             "Your suggestion will be posted as an embed in this channel with voting buttons attached."),
            ("📋 Submission Guidelines",
             "• **Be specific** — vague suggestions are difficult to evaluate or implement\n"
             "• **Search first** — avoid duplicating existing suggestions\n"
             "• **One idea per submission** — do not combine multiple requests into one post\n"
             "• **Be respectful** — personal attacks or disrespectful language will get the suggestion removed\n"
             "• **Explain the why** — tell us *how* this would benefit the server and community"),
            ("🏆 What Happens Next",
             "**1.** Staff reviews all open suggestions regularly.\n"
             "**2.** High-vote suggestions are discussed in management channels.\n"
             "**3.** Accepted suggestions are added to the development and planning roadmap.\n"
             "**4.** You will be notified in your suggestion post when the status changes."),
            ("🚫 What Will Be Removed",
             "• Suggestions that are offensive, inappropriate, or violate server rules\n"
             "• Duplicate submissions that already exist in this channel\n"
             "• Posts that are not genuine suggestions (memes, spam, tests)\n"
             "• Suggestions from members who have been warned for prior misuse"),
        ]:
            e1.add_field(name=n, value=v, inline=False)
        e1.set_footer(text=self._ft(guild.name, "suggestions:guide"))

        # ── Slot 2: Voting guide (panel message) ──────────────────────────────
        e2 = PremiumEmbed(
            title="🗳️ Voting System Guide",
            description=(
                "Every suggestion receives a voting panel. Community members and staff "
                "both interact with it — here is how each button works.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for n, v in [
            ("👍 Upvote", "You support this idea and would like to see it implemented on the server."),
            ("👎 Downvote", "You do not think this idea is a good fit for the community."),
            ("✅ Accept", "**[Staff only]** — Suggestion approved and added to the roadmap."),
            ("🤔 Under Consideration", "**[Staff only]** — Suggestion is being actively discussed by the team."),
            ("❌ Deny", "**[Staff only]** — Suggestion will not be implemented at this time."),
            ("📌 Voting Rules",
             "• Each member may only vote once per suggestion\n"
             "• Staff may remove suggestions that violate the posting guidelines above\n"
             "• Vote manipulation using alternative accounts will result in a warning or ban\n"
             "• Staff vote counts are not weighted — all votes are equal"),
        ]:
            e2.add_field(name=n, value=v, inline=False)
        e2.set_footer(text=self._ft(guild.name, "suggestions:panel"))

        m1 = await self._slot_send_or_edit(channel, "suggestions:guide", [e1])
        await asyncio.sleep(0.4)
        m2 = await self._slot_send_or_edit(channel, "suggestions:panel", [e2])
        return m2

    async def _content_tickets(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed
        from support.ticket_ui import TicketCreationView

        # ── Slot 1: Support Center information ────────────────────────────────
        e1 = PremiumEmbed.info(
            title="🎫 Veyra Support Center",
            description=(
                f"Welcome to the **{guild.name}** Support Center.\n\n"
                "Our dedicated staff team is here to assist you with any questions, issues, or concerns. "
                "Select your department from the menu below to open a **private, confidential ticket** "
                "with our team.\n\n"
                "Please provide as much detail as possible — it helps us resolve your issue faster.\n\u200b"
            ),
        )
        for n, v in [
            ("📂 Available Departments",
             "🎫 **General Support** — General questions and account assistance\n"
             "⛏️ **Minecraft Support** — In-game bugs, lost items, and server issues\n"
             "🐛 **Bug Reports** — Technical bugs with the bot or server infrastructure\n"
             "🚨 **Player Reports** — Report a member for breaking the rules\n"
             "⚖️ **Appeals** — Appeal a ban, mute, kick, or other moderation action\n"
             "🤝 **Partnership** — Apply for a community or brand partnership\n"
             "📋 **Staff Application** — Apply to join the Veyra staff team\n"
             "📌 **Other** — Anything that does not fit the categories above"),
            ("⏱️ Response Times",
             "Our staff team typically responds within **1–4 hours** during active periods. "
             "Complex cases involving senior management may take up to **24 hours**. "
             "Please remain patient and respectful while awaiting a response."),
            ("📋 Ticket Rules",
             "• Provide as much relevant detail as possible in your opening message\n"
             "• Open one ticket per issue — do not submit duplicate requests\n"
             "• Do not ping staff members directly — they will respond in your ticket\n"
             "• Be respectful at all times — abusive behaviour in tickets will result in a warning"),
            ("🔒 Privacy Notice",
             "All ticket contents are private between you and the staff team. "
             "Transcripts of closed tickets are archived in a **staff-only channel** for accountability. "
             "Your personal information is never shared with third parties."),
        ]:
            e1.add_field(name=n, value=v, inline=False)
        e1.set_footer(text=self._ft(guild.name, "tickets:info"))

        # ── Slot 2: Interactive panel with dropdown ────────────────────────────
        e2 = PremiumEmbed(
            title="📂 Open a Support Ticket",
            description=(
                "Select your department from the dropdown below to open a private ticket.\n\n"
                "**Be specific** in your opening message — it helps us resolve your issue faster."
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        e2.set_footer(text=self._ft(guild.name, "tickets:panel"))

        view = TicketCreationView(bot) if bot else TicketCreationView()

        m1 = await self._slot_send_or_edit(channel, "tickets:info",  [e1])
        await asyncio.sleep(0.4)
        m2 = await self._slot_send_or_edit(channel, "tickets:panel", [e2], view=view)
        return m2

    async def _content_verification(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="🛡️ Community Verification Gateway",
            description=(
                f"Welcome to **{guild.name}**!\n\n"
                "To protect our community from automated bot accounts and bad actors, "
                "we require a simple one-click verification before granting full server access.\n\n"
                "**Click the ✅ Verify to Enter button below.** "
                "Access is granted **instantly** — no forms, no wait time, "
                "and no personal information is required.\n\u200b"
            ),
            color=PremiumEmbed.SUCCESS_COLOR,
        )
        for n, v in [
            ("🎯 What You Unlock After Verification",
             "• Full access to all community channels and voice rooms\n"
             "• Ability to chat, react, share, and participate in events\n"
             "• Access to **#suggestions**, **#giveaways**, **#gallery**, and **#clips**\n"
             "• The **✅ Verified** role displayed on your server profile"),
            ("🔒 Why Do We Require Verification?",
             "Verification protects the community from:\n"
             "• Automated bot accounts used to spam or disrupt servers\n"
             "• Raid accounts that join with intent to cause harm\n"
             "• Bad-faith accounts created to evade previous bans\n\n"
             "Your privacy is fully protected — we only confirm that you are a real human account."),
            ("⚡ How the Verification Process Works",
             "**1.** Click the green **✅ Verify to Enter** button below.\n"
             "**2.** The Verified role is assigned to your account instantly.\n"
             "**3.** All community channels will immediately become visible to you.\n"
             "**4.** That's it — welcome to the community! 🎉"),
            ("🆘 Having Trouble Verifying?",
             "If the button does not respond, try:\n"
             "• Refreshing your Discord client (Ctrl+R / Cmd+R)\n"
             "• Ensuring you are not in a call while clicking\n\n"
             "If the issue persists, click **Need Help?** below or open a ticket in **#tickets** "
             "and a staff member will verify you manually."),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "verification:panel"))
        return await self._slot_send_or_edit(channel, "verification:panel", [e], view=VerificationSupportView())

    async def _content_staff(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="🛡️ Staff Operations Center",
            description=(
                f"Welcome to the **{guild.name}** internal staff channel.\n\n"
                "This channel is **restricted to active staff members only**. "
                "All discussions must remain professional, confidential, and focused on server operations. "
                "Do not share any information from this channel externally under any circumstances.\n\u200b"
            ),
            color=0x2B2D31,
        )
        for n, v in [
            ("📋 Core Staff Commands",
             "`/staff dashboard` — Full operations dashboard with live metrics\n"
             "`/staff leaderboard` — Staff activity and performance rankings\n"
             "`/staff analytics` — Ticket volume, resolution times, and trends\n"
             "`/operations health` — Detailed server health report\n"
             "`/operations diagnostics` — Run full system diagnostics"),
            ("🎫 Ticket Management",
             "Claim tickets with the **🙋 Claim** button — only one staff member per ticket at a time.\n"
             "Close tickets with **🔒 Close** — a transcript is automatically archived in **#ticket-logs**.\n"
             "Use `/support deploy` to re-deploy the ticket panel in **#tickets** if it is ever deleted."),
            ("🔧 Infrastructure Tools",
             "`/repair` — Restore missing panels, channels, roles, or DB records\n"
             "`/rebuild` — Full server diff scan followed by a targeted repair pass\n"
             "`/auto status` — Check infrastructure and embed version integrity\n"
             "`/auto reset` — **⛔ Dangerous:** Wipes all Veyra data for this guild (Founder only)"),
            ("🛡️ Moderation Commands",
             "`/ban` `/kick` `/mute` `/warn` — Standard moderation actions (all logged)\n"
             "`/security lockdown` — Activate VeyraShield emergency server lockdown\n"
             "`/security status` — View current threat scores and shield activity\n"
             "`/security whitelist add` — Add a trusted user to the security whitelist"),
            ("📌 Staff Expectations",
             "• Respond to claimed tickets within **4 hours**\n"
             "• Log all significant moderation actions with clear notes\n"
             "• Coordinate major decisions with management before acting unilaterally\n"
             "• You are a representative of this community — professionalism is mandatory at all times"),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "staff:ops"))
        return await self._slot_send_or_edit(channel, "staff:ops", [e])

    async def _content_status(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed
        import time as _time

        e = PremiumEmbed(
            title="🟢 Veyra Enterprise — Live System Status",
            description=(
                f"**{guild.name}** infrastructure is powered by **Veyra Enterprise**. "
                "All systems are continuously monitored. Status changes and incidents are "
                "posted here automatically by the monitoring system.\n\u200b"
            ),
            color=PremiumEmbed.SUCCESS_COLOR,
        )
        for n, v, inline in [
            ("🤖 Bot Status",      "🟢 Online & Operational", True),
            ("🗄️ Database",        "🟢 Connected",            True),
            ("🛡️ VeyraShield",     "🟢 Active",               True),
            ("📡 Discord API",     "🟢 Connected",            True),
            ("🎫 Support Engine",  "🟢 Operational",          True),
            ("🔐 Verification",    "🟢 Active",               True),
            ("📰 Content Engine",  "🟢 Running",              True),
            ("⚙️ Operations",      "🟢 Healthy",              True),
        ]:
            e.add_field(name=n, value=v, inline=inline)
        e.add_field(name="⏱️ Last Setup / Repair", value=f"<t:{int(_time.time())}:F>", inline=False)
        e.add_field(
            name="📊 Detailed Monitoring",
            value=(
                "Use `/operations health` for a full health report with latency metrics.\n"
                "Use `/auto status` to verify infrastructure and embed integrity.\n"
                "Incident alerts are posted in this channel automatically."
            ),
            inline=False,
        )
        e.set_footer(text=self._ft(guild.name, "status:dashboard"))
        return await self._slot_send_or_edit(channel, "status:dashboard", [e])

    async def _content_general(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        member_count = guild.member_count or 0
        e = PremiumEmbed(
            title=f"💬 Welcome to {guild.name}!",
            description=(
                f"You've arrived at the **general** community hub for **{guild.name}**.\n\n"
                "This is where the community comes together — introduce yourself, share your thoughts, "
                "help other members, and enjoy the conversation. "
                "Keep it friendly, on-topic, and respectful.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for n, v in [
            ("🚀 Getting Started",
             "📜 Read the rules → **#rules**\n"
             "✅ Get verified → **#verification** (unlocks all community channels)\n"
             "❓ Have a question? → **#faq** or open a ticket in **#tickets**\n"
             "💡 Got an idea? → `/suggest` in **#suggestions**"),
            ("🌐 Community at a Glance",
             f"👥 Members: **{member_count:,}**\n"
             "🎮 Minecraft server: See **#faq** for the connection address\n"
             "🎫 Support: **#tickets** — available 24/7\n"
             "🎉 Events & prizes: **#events** and **#giveaways**"),
            ("📋 Channel Guide",
             "💬 **#general** — Main community chat (you are here)\n"
             "📢 **#announcements** — Official news and updates\n"
             "💡 **#suggestions** — Submit improvement ideas\n"
             "📰 **#minecraft-news** — Automated Minecraft intelligence feed\n"
             "🎥 **#clips** / 📷 **#gallery** — Share your content and builds"),
            ("🎉 We're Glad You're Here!",
             f"You're joining a growing community of **{member_count:,}** members. "
             "If you ever need help, the staff team is always available in **#tickets**. "
             "We hope you enjoy your time here!"),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "general:welcome"))
        return await self._slot_send_or_edit(channel, "general:welcome", [e])

    async def _content_support(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed.info(
            title="🤝 Quick Community Support",
            description=(
                "Welcome to the **Quick Support** channel.\n\n"
                "This channel is monitored by staff and experienced community members. "
                "Post your question here for a fast, public response.\n\n"
                "**For private, sensitive, or complex matters**, please open a ticket in "
                "**#tickets** instead — staff will handle it in a secure, private channel.\n\u200b"
            ),
        )
        for n, v in [
            ("❓ When to Use This Channel",
             "• Quick, straightforward questions about the server or game\n"
             "• General guidance and help from the community\n"
             "• Simple troubleshooting that does not require privacy\n"
             "• Asking where to find something or how to use a feature"),
            ("🎫 When to Open a Ticket Instead",
             "• Ban / mute appeals\n"
             "• Player reports with evidence\n"
             "• Partnership and staff applications\n"
             "• Billing or donation-related issues\n"
             "• Any matter requiring privacy or staff-only visibility"),
            ("⚡ Tips for Faster Help",
             "• Be specific — describe the problem clearly and concisely\n"
             "• Include screenshots or error messages where relevant\n"
             "• Mention what you have already tried\n"
             "• Be patient — staff respond as quickly as possible"),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "support:quick"))
        return await self._slot_send_or_edit(channel, "support:quick", [e], view=SupportQuickView())

    async def _content_minecraft_news(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="📰 Minecraft Intelligence Feed",
            description=(
                "This channel is powered by the **Veyra Content Engine** and delivers "
                "automated Minecraft news, update alerts, and community announcements in real time.\n\n"
                "🔔 **Enable notifications** to be alerted the moment new content is published.\n\u200b"
            ),
            color=0x5D8A3C,
        )
        for n, v in [
            ("📡 Content Sources",
             "• ☕ **Java Edition** — Official Minecraft releases and Java snapshots\n"
             "• 📱 **Bedrock Edition** — Updates, preview builds, and patch notes\n"
             "• 📢 **Minecraft.net** — Official blog posts, community articles, and changelogs\n"
             "• 🔌 **Plugin Releases** — Major server plugin updates (Spigot, Paper, Velocity)\n"
             "• 🌐 **Minecraft Subreddit** — Trending community highlights and discussions"),
            ("🔄 Update Frequency",
             "Content is fetched and published **automatically** on a rolling schedule. "
             "Breaking updates (new releases, critical patches) are posted as soon as they are detected. "
             "Routine content is batched and published on a scheduled interval."),
            ("🏷️ Content Tags",
             "`[RELEASE]` — Major version release\n"
             "`[SNAPSHOT]` — Java snapshot or Bedrock preview build\n"
             "`[BLOG]` — Official Minecraft blog or community post\n"
             "`[COMMUNITY]` — Subreddit community highlight\n"
             "`[PLUGIN]` — Server plugin release or update"),
            ("⚙️ Managing Sources",
             "Staff with Administrator rank can manage sources using:\n"
             "`/content add_source` — Register a new source (RSS, subreddit, YouTube)\n"
             "`/content list_sources` — View all active content sources\n"
             "`/content remove_source` — Remove a source from the feed"),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "minecraft:feed"))
        return await self._slot_send_or_edit(channel, "minecraft:feed", [e])

    async def _content_downloads(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="📦 Mod & Plugin Update Feed",
            description=(
                "This channel is automatically populated with the latest **mod and plugin releases** "
                "sourced from Modrinth, CurseForge, and connected RSS feeds.\n\n"
                "🔔 **Enable notifications** to be alerted when your installed mods receive "
                "updates or critical security patches.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        for n, v in [
            ("📡 Tracked Sources",
             "• **Modrinth** — Modern open-source Minecraft mod and plugin registry\n"
             "• **CurseForge** — Largest Minecraft mod library and community platform\n"
             "• **SpigotMC** — Premium and free Bukkit/Spigot server plugin marketplace\n"
             "• **Hangar** — PaperMC's official plugin registry for Paper and Folia\n"
             "• **Custom RSS** — Any additional feeds registered by staff"),
            ("🏷️ Update Tags",
             "`[MOD]` — Mod release or update (Modrinth / CurseForge)\n"
             "`[PLUGIN]` — Server plugin release (Spigot / Paper / Hangar)\n"
             "`[RESOURCEPACK]` — Resource pack release or update\n"
             "`[DATAPACK]` — Custom datapack release\n"
             "`[SECURITY]` — Critical security patch — **update immediately**"),
            ("⚙️ Adding Sources",
             "Administrators can register additional sources using `/content add_source`. "
             "Supported inputs: Modrinth project IDs, CurseForge project slugs, "
             "SpigotMC resource IDs, and custom RSS feed URLs."),
            ("📥 Download Safety",
             "Always download mods and plugins from the **official source links** in each post. "
             "Never use third-party mirrors or untrusted file hosts. "
             "Verify file checksums when provided by the author."),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "downloads:feed"))
        return await self._slot_send_or_edit(channel, "downloads:feed", [e])

    async def _content_giveaways(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="🎉 Community Giveaways",
            description=(
                f"Welcome to the **{guild.name}** giveaways channel!\n\n"
                "Staff host regular community giveaways and prize events here. "
                "**Follow the entry instructions** on each active giveaway post to participate. "
                "Winners are announced directly in this channel.\n\n"
                "🔔 Enable notifications to be the first to enter every new giveaway.\n\u200b"
            ),
            color=PremiumEmbed.WARN_COLOR,
        )
        for n, v in [
            ("🎁 What We Give Away",
             "• In-game items, currency, ranks, and cosmetics\n"
             "• Discord Nitro subscriptions and server boosts\n"
             "• Steam games and digital game keys\n"
             "• Exclusive community roles and profile badges\n"
             "• Partner prizes and special community rewards"),
            ("📋 How to Enter",
             "**1.** Watch for a new giveaway post from staff.\n"
             "**2.** Follow the entry method in that post — this may be a reaction, slash command, or reply.\n"
             "**3.** Wait for the winner announcement — results are posted here after the giveaway ends.\n"
             "**4.** Winners must **claim their prize within 48 hours** or it is rerolled to a new winner."),
            ("⚠️ Giveaway Rules",
             "• One entry per member per giveaway unless stated otherwise\n"
             "• Alternative accounts used to gain extra entries result in a permanent ban\n"
             "• You must hold the **✅ Verified** role to be eligible for any prize\n"
             "• Staff and their immediate associates are not eligible for giveaways they host\n"
             "• Staff decisions on eligibility, winners, and prize distribution are final"),
            ("🚫 Disqualification",
             "Entries may be voided for: ban evasion, vote manipulation, alternative account use, "
             "or any behaviour that violates server rules. Disqualified entries cannot be appealed."),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "giveaways:info"))
        return await self._slot_send_or_edit(channel, "giveaways:info", [e])

    async def _content_server_chat(self, channel, guild, bot, roles_map):
        from infrastructure.embeds import PremiumEmbed

        e = PremiumEmbed(
            title="🎮 Discord ↔ Minecraft Live Bridge",
            description=(
                "This channel is connected to the **live in-game chat** via the Veyra bridge system.\n\n"
                "Messages posted here are **relayed to all players** currently on the Minecraft server. "
                "In-game messages are mirrored here in real time.\n\n"
                "**Keep it friendly — all in-game and Discord rules apply here equally.**\n\u200b"
            ),
            color=0x5D8A3C,
        )
        for n, v in [
            ("🔗 Bridge Status",
             "The bridge activates automatically when the game server is online. "
             "If messages are not being mirrored, the server may be offline, restarting, or the bridge "
             "plugin may need attention. Check **#system-status** or open a **🐛 Bug Report** in **#tickets**."),
            ("📋 Usage Guidelines",
             "• No spam — every message is broadcast to all online players\n"
             "• Keep language appropriate — both Discord and in-game rules apply\n"
             "• Do not share personal information in this channel\n"
             "• Staff can restrict bridge access for members who abuse it"),
            ("🎮 Message Format",
             "Messages from Discord appear in-game as:\n"
             "`[Discord] Username: message`\n\n"
             "Messages from in-game appear in Discord with the player's Minecraft username and avatar."),
            ("🛡️ Bridge Moderation",
             "Staff can mute individual members from bridge access without affecting their Discord permissions. "
             "Persistent abuse of the bridge channel will result in a server-wide mute being applied."),
        ]:
            e.add_field(name=n, value=v, inline=False)
        e.set_footer(text=self._ft(guild.name, "bridge:info"))
        return await self._slot_send_or_edit(channel, "bridge:info", [e])
