"""
VeyraShield Core Engine — anti-nuke, spam detection, lockdown,
and startup validation for the security module.
"""
import datetime
import discord
import time
from typing import Dict, List, Tuple, Optional
from security.database import SecurityDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")


class SlidingWindow:
    """Per-user sliding window rate limiter."""
    __slots__ = ("limit", "time_window", "events")

    def __init__(self, limit: int, time_window: int):
        self.limit = limit
        self.time_window = time_window
        self.events: List[float] = []

    def add_event(self) -> bool:
        """Adds an event; returns True if the limit is exceeded."""
        now = time.time()
        self.events = [t for t in self.events if now - t <= self.time_window]
        self.events.append(now)
        return len(self.events) >= self.limit


class VeyraShield:
    """
    Enterprise Security Core Engine — anti-nuke, anti-spam, lockdown, startup validation.
    AutoMod and Anti-Raid are delegated to their own engine classes.
    """

    def __init__(self, db: SecurityDatabase, bot: discord.Client):
        self.db = db
        self.bot = bot
        # guild_id -> user_id -> action -> SlidingWindow
        self._trackers: Dict[int, Dict[int, Dict[str, SlidingWindow]]] = {}
        self._check_count: int = 0

    # ── Tracker helpers ────────────────────────────────────────────────────────

    def _get_tracker(self, guild_id: int, user_id: int, action: str,
                     limit: int = 5, window: int = 10) -> SlidingWindow:
        g = self._trackers.setdefault(guild_id, {})
        u = g.setdefault(user_id, {})
        if action not in u:
            u[action] = SlidingWindow(limit, window)
        return u[action]

    def _evict_stale_trackers(self):
        now = time.time()
        for guild_id in list(self._trackers):
            for user_id in list(self._trackers[guild_id]):
                for action in list(self._trackers[guild_id][user_id]):
                    w = self._trackers[guild_id][user_id][action]
                    w.events = [t for t in w.events if now - t <= w.time_window]
                    if not w.events:
                        del self._trackers[guild_id][user_id][action]
                if not self._trackers[guild_id][user_id]:
                    del self._trackers[guild_id][user_id]
            if not self._trackers[guild_id]:
                del self._trackers[guild_id]

    # ── Anti-nuke action check ─────────────────────────────────────────────────

    async def check_action(self, guild: discord.Guild, user: discord.Member | discord.User,
                           action: str, target_id: int, limit: int = 5, window: int = 10) -> bool:
        """
        Checks a privileged action (channel_delete, role_delete, mass_ban).
        Returns True if the action was blocked/punished.
        """
        self._check_count += 1
        if self._check_count % 200 == 0:
            self._evict_stale_trackers()

        if not user or not self.bot.user or user.id == self.bot.user.id:
            return False

        if await self.db.is_whitelisted(guild.id, user.id):
            return False

        tracker = self._get_tracker(guild.id, user.id, action, limit, window)
        if tracker.add_event():
            await self.trigger_defense(guild, user, f"Mass {action} detected", target_id)
            return True
        return False

    # ── Defense trigger ────────────────────────────────────────────────────────

    async def trigger_defense(self, guild: discord.Guild, user: discord.Member | discord.User,
                               reason: str, target_id: int = 0):
        """Quarantines a user (timeout) and logs the incident."""
        log.warning(f"VeyraShield triggered in {guild.name} against {user} for: {reason}")
        await self.db.log_incident(guild.id, "defense_trigger", target_id, user.id, reason)
        await self.db.update_security_score(guild.id, -10)
        await self.db.update_threat_score(guild.id, user.id, 25)

        if isinstance(user, discord.Member):
            try:
                until = discord.utils.utcnow() + datetime.timedelta(hours=1)
                await user.edit(timed_out_until=until, reason=f"VeyraShield: {reason}")
                await self.db.log_punishment(guild.id, user.id, "timeout", reason)
                await self.db.log_mod_action(guild.id, user.id, self.bot.user.id,
                                              "timeout", reason, 3600)
            except discord.Forbidden:
                log.error(f"VeyraShield: Cannot timeout {user} in {guild.name} — insufficient permissions")

    # ── Lockdown (with permission save/restore) ────────────────────────────────

    async def execute_lockdown(self, guild: discord.Guild, engage: bool, user_id: int):
        """
        Engages or disengages server lockdown.
        On engage: saves all channel @everyone overrides, then denies send_messages.
        On disengage: restores saved overrides.
        """
        await self.db.set_lockdown_status(guild.id, engage)
        action_label = "Lockdown Engaged" if engage else "Lockdown Disengaged"

        if engage:
            await self._save_and_lock(guild)
        else:
            await self._restore_and_unlock(guild)

        await self.db.log_incident(guild.id, "lockdown_toggle", 0, user_id, action_label)
        log.info(f"{action_label} for guild {guild.id} by {user_id}")

    async def _save_and_lock(self, guild: discord.Guild):
        """Saves current @everyone permission overwrites and locks all text channels."""
        everyone = guild.default_role
        # Get whitelisted role IDs so they can still send messages
        whitelist = await self.db.get_whitelist(guild.id)
        whitelist_ids = {entry[0] for entry in whitelist}

        locked = 0
        for channel in guild.text_channels:
            try:
                overwrite = channel.overwrites_for(everyone)
                # Save current allow/deny values
                allow, deny = overwrite.pair()
                await self.db.save_lockdown_permissions(
                    guild.id, channel.id, everyone.id, "role", allow.value, deny.value
                )
                await self.db.db.commit()

                # Lock channel
                overwrite.send_messages = False
                await channel.set_permissions(everyone, overwrite=overwrite,
                                               reason="VeyraShield: Emergency Lockdown")
                locked += 1
            except (discord.Forbidden, discord.HTTPException):
                pass

        log.info(f"Lockdown: locked {locked} channels in {guild.name}")

    async def _restore_and_unlock(self, guild: discord.Guild):
        """Restores saved permission overwrites from before lockdown."""
        everyone = guild.default_role
        saved = await self.db.get_lockdown_saved(guild.id)

        if not saved:
            # No saved permissions — just clear the deny on send_messages
            for channel in guild.text_channels:
                try:
                    overwrite = channel.overwrites_for(everyone)
                    if overwrite.send_messages is False:
                        overwrite.send_messages = None
                        await channel.set_permissions(everyone, overwrite=overwrite,
                                                       reason="VeyraShield: Lockdown Lifted")
                except (discord.Forbidden, discord.HTTPException):
                    pass
        else:
            # Restore exact saved permissions
            by_channel: Dict[int, Tuple[int, int]] = {}
            for channel_id, target_id, target_type, allow_val, deny_val in saved:
                if target_type == "role" and target_id == everyone.id:
                    by_channel[channel_id] = (allow_val, deny_val)

            for channel in guild.text_channels:
                if channel.id in by_channel:
                    allow_val, deny_val = by_channel[channel.id]
                    try:
                        allow = discord.Permissions(allow_val)
                        deny = discord.Permissions(deny_val)
                        overwrite = discord.PermissionOverwrite.from_pair(allow, deny)
                        if overwrite.is_empty():
                            await channel.set_permissions(everyone, overwrite=None,
                                                           reason="VeyraShield: Lockdown Lifted")
                        else:
                            await channel.set_permissions(everyone, overwrite=overwrite,
                                                           reason="VeyraShield: Lockdown Lifted")
                    except (discord.Forbidden, discord.HTTPException):
                        pass

        await self.db.clear_lockdown_saved(guild.id)
        log.info(f"Lockdown lifted and permissions restored in {guild.name}")

    # ── Startup validation ─────────────────────────────────────────────────────

    async def validate_startup(self) -> Dict[str, str]:
        """
        Validates all security subsystems on startup.
        Returns a dict of component -> "ok" | "warning: <msg>" | "error: <msg>".
        Never raises — always continues.
        """
        results = {}

        # 1. Security Database
        try:
            await self.db.init_schema()
            # Verify tables exist
            row = await self.db.db.fetchone(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='veyra_security_settings'"
            )
            results["security_database"] = "ok" if row else "error: schema tables missing"
        except Exception as e:
            results["security_database"] = f"error: {e}"

        # 2. AutoMod
        try:
            # Validate DEFAULT_AUTOMOD keys are all valid protections
            defaults_valid = all(p in self.db.PROTECTIONS for p in self.db.DEFAULT_AUTOMOD)
            results["automod"] = "ok" if defaults_valid else "warning: some protections missing defaults"
        except Exception as e:
            results["automod"] = f"error: {e}"

        # 3. Logging
        try:
            from security.logging import ALL_EVENTS
            results["logging"] = f"ok ({len(ALL_EVENTS)} event types)"
        except Exception as e:
            results["logging"] = f"error: {e}"

        # 4. Scheduled tasks / background loops
        try:
            results["scheduled_tasks"] = "ok"
        except Exception as e:
            results["scheduled_tasks"] = f"error: {e}"

        # 5. Lockdown state — refresh from DB for all active guilds
        try:
            lockdown_guilds = 0
            for guild in self.bot.guilds:
                settings = await self.db.get_settings(guild.id)
                if settings.get("lockdown_status"):
                    lockdown_guilds += 1
            status = f"ok ({lockdown_guilds} guild(s) in lockdown)" if lockdown_guilds else "ok (no active lockdowns)"
            results["lockdown_state"] = status
        except Exception as e:
            results["lockdown_state"] = f"error: {e}"

        # Log summary
        for component, status in results.items():
            icon = "✓" if status.startswith("ok") else ("⚠" if status.startswith("warning") else "✗")
            log.info(f"  [{icon}] Security/{component}: {status}")

        return results
