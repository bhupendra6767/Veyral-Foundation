"""
VeyraShield AutoMod Engine — 14 enterprise-grade message protections.
"""
import re
import time
import unicodedata
from typing import Dict, List, Optional, Tuple
import discord
from security.database import SecurityDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")

# ── Detection patterns ─────────────────────────────────────────────────────────

_RE_DISCORD_INVITE = re.compile(
    r'(?:https?://)?(?:www\.)?(?:discord\.(?:gg|io|me|li|com/invite)|discordapp\.com/invite)/[a-zA-Z0-9\-_]+',
    re.IGNORECASE
)
_RE_GENERIC_URL = re.compile(
    r'https?://[^\s<>"]+|www\.[^\s<>"]+',
    re.IGNORECASE
)
_RE_DISCORD_TOKEN = re.compile(
    r'[MNO][A-Za-z0-9_-]{23,25}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,38}'
)
_RE_ZALGO = re.compile(r'[\u0300-\u036f\u0489\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]{3,}')

_PHISHING_KEYWORDS = frozenset([
    "free-nitro", "discordnitro", "discord-gift", "discordgift", "dlscord",
    "discorc", "discerd", "discordapp.gift", "nitro.gift", "discoord",
    "steamcommunity.ru", "steamcommuntiy", "steamcornmunity", "stearnmcommunity",
    "csgofast", "csgoroll", "free-robux", "roblox-free", "discord-airdrop",
    "discord-verify.com", "dscrd.com", "discrod.com"
])

_SCAM_PATTERNS = [
    re.compile(r'discord[.\-_]?gift', re.I),
    re.compile(r'free\s*nitro', re.I),
    re.compile(r'@everyone.*https?://', re.I | re.S),
    re.compile(r'steam.*trade.*offer', re.I),
    re.compile(r'get\s+free\s+discord', re.I),
    re.compile(r'claim\s+your\s+nitro', re.I),
]

_ADVERTISEMENT_PATTERNS = [
    re.compile(r'join\s+(my|our|the)\s+server', re.I),
    re.compile(r'discord\.gg/[a-zA-Z0-9]+.*(?:join|server|community)', re.I),
    re.compile(r'check\s+out\s+(?:my|our)\s+(?:server|discord)', re.I),
]

_SELFBOT_PATTERNS = [
    re.compile(r'using\s+selfbot', re.I),
    re.compile(r'(?:discord|dsc)\.py\s+selfbot', re.I),
    re.compile(r'\$\d+\s+nitro\s+giveaway', re.I),
]


class SlidingWindow:
    """Thread-safe sliding window event counter."""
    __slots__ = ("limit", "time_window", "events")

    def __init__(self, limit: int, time_window: int):
        self.limit = limit
        self.time_window = time_window
        self.events: List[float] = []

    def add_event(self) -> bool:
        now = time.time()
        self.events = [t for t in self.events if now - t <= self.time_window]
        self.events.append(now)
        return len(self.events) >= self.limit

    def count(self) -> int:
        now = time.time()
        self.events = [t for t in self.events if now - t <= self.time_window]
        return len(self.events)


class AutoModEngine:
    """Evaluates every incoming message against all enabled automod protections."""

    _CACHE_TTL = 300  # 5 minutes

    def __init__(self, db: SecurityDatabase, bot: discord.Client):
        self.db = db
        self.bot = bot
        # guild_id -> {"settings": dict, "expires": float}
        self._settings_cache: Dict[int, dict] = {}
        # guild_id -> user_id -> protection -> SlidingWindow
        self._spam_windows: Dict[int, Dict[int, SlidingWindow]] = {}
        # guild_id -> user_id -> protection -> int (violation count for warn_first)
        self._violation_counts: Dict[int, Dict[int, Dict[str, int]]] = {}
        self._evict_counter = 0

    # ── Settings caching ───────────────────────────────────────────────────────

    async def _get_settings(self, guild_id: int) -> dict:
        entry = self._settings_cache.get(guild_id)
        if entry and time.time() < entry["expires"]:
            return entry["settings"]
        settings = await self.db.get_automod_settings(guild_id)
        self._settings_cache[guild_id] = {"settings": settings, "expires": time.time() + self._CACHE_TTL}
        return settings

    def invalidate_cache(self, guild_id: int):
        self._settings_cache.pop(guild_id, None)

    # ── Ignore checks ──────────────────────────────────────────────────────────

    async def _is_ignored(self, guild_id: int, protection: str,
                          channel_id: int, role_ids: List[int]) -> bool:
        ignores = await self.db.get_automod_ignores(guild_id, protection)
        for target_id, target_type in ignores:
            if target_type == "channel" and target_id == channel_id:
                return True
            if target_type == "role" and target_id in role_ids:
                return True
        return False

    # ── Spam window helpers ────────────────────────────────────────────────────

    def _get_spam_window(self, guild_id: int, user_id: int, threshold: int) -> SlidingWindow:
        g = self._spam_windows.setdefault(guild_id, {})
        if user_id not in g:
            g[user_id] = SlidingWindow(threshold, 6)
        return g[user_id]

    def _get_violation_count(self, guild_id: int, user_id: int, protection: str) -> int:
        return self._violation_counts.get(guild_id, {}).get(user_id, {}).get(protection, 0)

    def _increment_violation(self, guild_id: int, user_id: int, protection: str) -> int:
        g = self._violation_counts.setdefault(guild_id, {})
        u = g.setdefault(user_id, {})
        u[protection] = u.get(protection, 0) + 1
        return u[protection]

    # ── Memory eviction ────────────────────────────────────────────────────────

    def _maybe_evict(self):
        self._evict_counter += 1
        if self._evict_counter % 500 != 0:
            return
        now = time.time()
        for gid in list(self._settings_cache):
            if now >= self._settings_cache[gid]["expires"]:
                del self._settings_cache[gid]
        # Evict stale spam windows
        for gid in list(self._spam_windows):
            for uid in list(self._spam_windows[gid]):
                w = self._spam_windows[gid][uid]
                w.events = [t for t in w.events if now - t <= w.time_window]
                if not w.events:
                    del self._spam_windows[gid][uid]
            if not self._spam_windows[gid]:
                del self._spam_windows[gid]

    # ── Detection helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _count_emoji(text: str) -> int:
        count = 0
        for char in text:
            cp = ord(char)
            if (0x1F600 <= cp <= 0x1F64F or 0x1F300 <= cp <= 0x1F5FF or
                    0x1F680 <= cp <= 0x1F6FF or 0x2600 <= cp <= 0x26FF or
                    0x2700 <= cp <= 0x27BF or 0xFE00 <= cp <= 0xFE0F):
                count += 1
        return count

    @staticmethod
    def _caps_percent(text: str) -> float:
        letters = [c for c in text if c.isalpha()]
        if len(letters) < 10:
            return 0.0
        upper = sum(1 for c in letters if c.isupper())
        return (upper / len(letters)) * 100

    @staticmethod
    def _unicode_abuse_percent(text: str) -> float:
        if len(text) < 5:
            return 0.0
        unusual = sum(1 for c in text if ord(c) > 0x2000 and not (0x1F300 <= ord(c) <= 0x1FAFF))
        return (unusual / len(text)) * 100

    @staticmethod
    def _is_phishing_url(url: str) -> bool:
        url_lower = url.lower()
        for keyword in _PHISHING_KEYWORDS:
            if keyword in url_lower:
                return True
        return False

    @staticmethod
    def _is_scam(text: str) -> bool:
        for pattern in _SCAM_PATTERNS:
            if pattern.search(text):
                return True
        return False

    # ── Main entry point ───────────────────────────────────────────────────────

    async def check_message(self, message: discord.Message) -> Optional[Tuple[str, str, str]]:
        """
        Returns (protection_name, action, reason) if a violation is detected,
        or None if the message is clean.
        """
        if message.author.bot or not message.guild:
            return None

        self._maybe_evict()

        guild_id = message.guild.id
        user_id = message.author.id
        content = message.content or ""

        # Whitelisted users bypass all automod
        if await self.db.is_whitelisted(guild_id, user_id):
            return None

        settings = await self._get_settings(guild_id)
        member = message.author
        role_ids = [r.id for r in member.roles] if isinstance(member, discord.Member) else []

        checks = [
            ("token_leak",    self._check_token_leak),
            ("discord_scam",  self._check_discord_scam),
            ("phishing",      self._check_phishing),
            ("mass_ping",     self._check_mass_ping),
            ("zalgo",         self._check_zalgo),
            ("spam",          self._check_spam),
            ("invite",        self._check_invite),
            ("advertisement", self._check_advertisement),
            ("link",          self._check_link),
            ("mention_spam",  self._check_mention_spam),
            ("emoji_spam",    self._check_emoji_spam),
            ("caps",          self._check_caps),
            ("unicode_abuse", self._check_unicode_abuse),
            ("selfbot",       self._check_selfbot),
        ]

        for protection, check_fn in checks:
            cfg = settings.get(protection, {})
            if not cfg.get("enabled"):
                continue
            if await self._is_ignored(guild_id, protection, message.channel.id, role_ids):
                continue

            triggered, reason = check_fn(message, content, cfg)
            if triggered:
                action = cfg.get("action", "delete")
                warn_first = cfg.get("warn_first", True)
                if warn_first:
                    violations = self._increment_violation(guild_id, user_id, protection)
                    if violations <= 1:
                        # First offence: warn only
                        action = "warn"
                    # else: use configured action
                else:
                    self._increment_violation(guild_id, user_id, protection)
                return protection, action, reason

        return None

    # ── Individual checks ──────────────────────────────────────────────────────

    def _check_spam(self, message, content, cfg) -> Tuple[bool, str]:
        threshold = cfg.get("threshold", 5)
        window = self._get_spam_window(message.guild.id, message.author.id, threshold)
        if window.add_event():
            return True, f"Message spam ({window.count()} messages in 6s)"
        return False, ""

    def _check_invite(self, message, content, cfg) -> Tuple[bool, str]:
        if _RE_DISCORD_INVITE.search(content):
            return True, "Posted a Discord server invite"
        return False, ""

    def _check_link(self, message, content, cfg) -> Tuple[bool, str]:
        urls = _RE_GENERIC_URL.findall(content)
        if urls:
            return True, f"Posted an external link"
        return False, ""

    def _check_discord_scam(self, message, content, cfg) -> Tuple[bool, str]:
        if _is_scam := _RE_DISCORD_INVITE.search(content):
            pass
        if self._is_scam(content):
            return True, "Discord scam/phishing content detected"
        return False, ""

    def _check_phishing(self, message, content, cfg) -> Tuple[bool, str]:
        for url in _RE_GENERIC_URL.findall(content):
            if self._is_phishing_url(url):
                return True, f"Known phishing URL detected"
        return False, ""

    def _check_mention_spam(self, message, content, cfg) -> Tuple[bool, str]:
        threshold = cfg.get("threshold", 5)
        count = len(message.mentions) + len(message.role_mentions)
        if count >= threshold:
            return True, f"Mention spam ({count} mentions)"
        return False, ""

    def _check_emoji_spam(self, message, content, cfg) -> Tuple[bool, str]:
        threshold = cfg.get("threshold", 15)
        count = self._count_emoji(content)
        # Also count custom emoji :name:
        count += content.count("<:") + content.count("<a:")
        if count >= threshold:
            return True, f"Emoji spam ({count} emoji)"
        return False, ""

    def _check_mass_ping(self, message, content, cfg) -> Tuple[bool, str]:
        if message.mention_everyone:
            return True, "@everyone/@here ping"
        return False, ""

    def _check_caps(self, message, content, cfg) -> Tuple[bool, str]:
        threshold = cfg.get("threshold", 70)
        pct = self._caps_percent(content)
        if pct >= threshold:
            return True, f"Excessive caps ({pct:.0f}%)"
        return False, ""

    def _check_unicode_abuse(self, message, content, cfg) -> Tuple[bool, str]:
        threshold = cfg.get("threshold", 50)
        pct = self._unicode_abuse_percent(content)
        if pct >= threshold:
            return True, f"Unicode abuse ({pct:.0f}% unusual chars)"
        return False, ""

    def _check_zalgo(self, message, content, cfg) -> Tuple[bool, str]:
        if _RE_ZALGO.search(content):
            return True, "Zalgo/combining-character text detected"
        return False, ""

    def _check_token_leak(self, message, content, cfg) -> Tuple[bool, str]:
        if _RE_DISCORD_TOKEN.search(content):
            return True, "Possible Discord bot token detected"
        return False, ""

    def _check_advertisement(self, message, content, cfg) -> Tuple[bool, str]:
        for pattern in _ADVERTISEMENT_PATTERNS:
            if pattern.search(content):
                return True, "Server advertisement detected"
        return False, ""

    def _check_selfbot(self, message, content, cfg) -> Tuple[bool, str]:
        for pattern in _SELFBOT_PATTERNS:
            if pattern.search(content):
                return True, "Selfbot pattern detected"
        return False, ""

    # ── Action executor ────────────────────────────────────────────────────────

    async def execute_action(self, message: discord.Message, protection: str,
                             action: str, reason: str, settings: dict):
        """Deletes the message and applies the configured punishment."""
        member = message.author
        guild = message.guild
        cfg = settings.get(protection, {})
        timeout_secs = cfg.get("timeout_duration", 300)

        # Always try to delete the message
        try:
            await message.delete()
        except (discord.NotFound, discord.Forbidden):
            pass

        if action == "warn":
            await self.db.add_warning(guild.id, member.id, self.bot.user.id,
                                      f"[AutoMod] {protection.replace('_', ' ').title()}: {reason}")
            await self.db.log_mod_action(guild.id, member.id, self.bot.user.id, "warn", reason)
            try:
                await member.send(
                    f"⚠️ **Warning** — **{guild.name}**\n"
                    f"**Reason:** AutoMod — {reason}"
                )
            except discord.Forbidden:
                pass
            return

        if not isinstance(member, discord.Member):
            return

        await self.db.log_mod_action(guild.id, member.id, self.bot.user.id, action, reason)
        await self.db.log_incident(guild.id, protection, message.channel.id, member.id, reason)
        await self.db.update_threat_score(guild.id, member.id, 15)
        await self.db.update_security_score(guild.id, -5)

        try:
            if action == "timeout":
                import datetime
                until = discord.utils.utcnow() + datetime.timedelta(seconds=timeout_secs)
                await member.edit(timed_out_until=until, reason=f"AutoMod: {reason}")
            elif action == "kick":
                await member.kick(reason=f"AutoMod: {reason}")
            elif action == "ban":
                await guild.ban(member, reason=f"AutoMod: {reason}", delete_message_days=1)
        except discord.Forbidden:
            log.warning(f"AutoMod: Insufficient permissions to {action} {member} in {guild.name}")
        except discord.HTTPException as e:
            log.error(f"AutoMod: HTTP error executing {action} on {member}: {e}")
