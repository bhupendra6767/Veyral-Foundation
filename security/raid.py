"""
VeyraShield Anti-Raid Engine — join rate detection, alt detection,
raid mode, emergency lockdown, and threat scoring.
"""
import datetime
import time
from typing import Dict, List, Optional
import discord
from security.database import SecurityDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")


class AntiRaidEngine:
    """Detects and responds to raid attempts."""

    def __init__(self, db: SecurityDatabase, bot: discord.Client):
        self.db = db
        self.bot = bot
        # guild_id -> raid_mode_active (in-memory cache)
        self._raid_mode: Dict[int, bool] = {}
        # guild_id -> list of (user_id, timestamp) for join velocity tracking
        self._join_buffer: Dict[int, List[tuple]] = {}

    # ── Join analysis ──────────────────────────────────────────────────────────

    async def on_member_join(self, member: discord.Member) -> Optional[str]:
        """
        Evaluates a joining member. Returns an action string if raid is detected,
        else None. Possible actions: "ban_alt", "raid_mode", None.
        """
        guild = member.guild
        guild_id = guild.id

        config = await self.db.get_raid_config(guild_id)

        # Calculate account age
        account_age_days = (datetime.datetime.now(datetime.timezone.utc) - member.created_at).days

        # Log the join
        await self.db.log_join(guild_id, member.id, float(account_age_days))

        # ── Alt / young account detection ──────────────────────────────────
        min_age = config.get("min_account_age_days", 7)
        if account_age_days < min_age:
            await self.db.update_threat_score(guild_id, member.id, 30)
            log.info(f"Raid: Young account joined {guild.name}: {member} ({account_age_days}d old)")

        # ── Join rate detection ────────────────────────────────────────────
        if not config.get("join_rate_enabled", True):
            return None

        threshold = config.get("join_rate_threshold", 10)
        window = config.get("join_rate_window", 10)
        recent_joins = await self.db.get_recent_joins(guild_id, window)

        if len(recent_joins) >= threshold:
            # Raid detected
            await self.db.update_security_score(guild_id, -20)
            await self.db.log_incident(guild_id, "raid_detected", member.id, member.id,
                                       f"{len(recent_joins)} joins in {window}s")
            await self.db.set_raid_config(guild_id, raid_mode_active=1, last_raid=time.time())
            self._raid_mode[guild_id] = True
            log.warning(f"Raid detected in {guild.name}: {len(recent_joins)} joins in {window}s")

            if config.get("auto_lockdown", True):
                await self._execute_raid_lockdown(guild)

            # Kick recent young accounts if this is a clear raid
            if account_age_days < min_age:
                try:
                    await member.kick(reason="VeyraShield: Raid protection — young account during raid")
                    return "ban_alt"
                except discord.Forbidden:
                    pass

            return "raid_mode"

        return None

    async def _execute_raid_lockdown(self, guild: discord.Guild):
        """Engages raid-mode verification lockdown without destroying existing perms."""
        everyone = guild.default_role
        locked_count = 0
        for channel in guild.text_channels:
            try:
                overwrite = channel.overwrites_for(everyone)
                if overwrite.send_messages is not False:
                    overwrite.send_messages = False
                    await channel.set_permissions(everyone, overwrite=overwrite,
                                                   reason="VeyraShield: Raid lockdown")
                    locked_count += 1
            except (discord.Forbidden, discord.HTTPException):
                pass
        log.info(f"Raid lockdown engaged in {guild.name}: locked {locked_count} channels")

    async def disengage_raid_mode(self, guild: discord.Guild, mod_id: int):
        """Manually disengages raid mode and restores @everyone send_messages."""
        await self.db.set_raid_config(guild.id, raid_mode_active=0)
        self._raid_mode[guild.id] = False
        everyone = guild.default_role
        for channel in guild.text_channels:
            try:
                overwrite = channel.overwrites_for(everyone)
                if overwrite.send_messages is False:
                    overwrite.send_messages = None
                    await channel.set_permissions(everyone, overwrite=overwrite,
                                                   reason="VeyraShield: Raid mode disengaged")
            except (discord.Forbidden, discord.HTTPException):
                pass
        await self.db.log_incident(guild.id, "raid_disengaged", 0, mod_id, "Raid mode manually disengaged")
        log.info(f"Raid mode disengaged in {guild.name} by {mod_id}")

    def is_raid_active(self, guild_id: int) -> bool:
        return self._raid_mode.get(guild_id, False)

    async def refresh_raid_state(self, guild_id: int):
        """Syncs in-memory raid state from DB on startup."""
        config = await self.db.get_raid_config(guild_id)
        self._raid_mode[guild_id] = config.get("raid_mode_active", False)

    # ── Threat scoring ─────────────────────────────────────────────────────────

    async def compute_member_threat(self, member: discord.Member) -> int:
        """Computes a 0–100 threat score for a member based on multiple signals."""
        score = 0
        now = datetime.datetime.now(datetime.timezone.utc)

        # Account age
        age_days = (now - member.created_at).days
        if age_days < 1:
            score += 40
        elif age_days < 7:
            score += 25
        elif age_days < 30:
            score += 10

        # No avatar
        if not member.avatar:
            score += 10

        # Default username pattern (User12345)
        import re
        if re.match(r'^[A-Za-z]+\d{4,}$', member.name):
            score += 5

        # DB-stored threat score
        db_score = await self.db.get_threat_score(member.guild.id, member.id)
        score += db_score // 2

        return min(100, score)

    # ── Join history ───────────────────────────────────────────────────────────

    async def get_join_history(self, guild_id: int, window_seconds: int = 300) -> List[tuple]:
        return await self.db.get_recent_joins(guild_id, window_seconds)

    async def cleanup(self, guild_id: int):
        await self.db.cleanup_old_joins(guild_id)
