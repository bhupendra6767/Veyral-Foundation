import time
from typing import Dict, List, Tuple
from core.database import DatabaseManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("release")


class RestoreSystem:
    """Handles safely restoring all guild configurations from a backup."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def validate_backup(self, backup_data: Dict) -> Tuple[bool, str]:
        """Validates backup data structure. Returns (is_valid, error_message)."""
        if not isinstance(backup_data, dict):
            return False, "Backup data must be a dictionary."
        for field in ("version", "guild_id", "timestamp"):
            if field not in backup_data:
                return False, f"Backup is missing required field: '{field}'."
        if not isinstance(backup_data.get("modules"), dict):
            return False, "Backup is missing or has invalid 'modules' field."
        return True, ""

    async def restore_backup(self, guild_id: int, backup_data: Dict) -> Tuple[bool, str]:
        """
        Restores all guild configuration inside a single atomic transaction.
        Returns (success, message). Rolls back the entire operation on any failure.
        """
        valid, err = await self.validate_backup(backup_data)
        if not valid:
            log.error(f"Restore failed for guild {guild_id}: {err}")
            return False, f"Invalid backup: {err}"

        backup_guild_id = backup_data.get("guild_id")
        if backup_guild_id != guild_id:
            msg = f"Guild ID mismatch: backup belongs to {backup_guild_id}, not {guild_id}."
            log.error(f"Restore failed: {msg}")
            return False, msg

        modules: Dict = backup_data.get("modules", {})
        if not modules:
            return False, "Backup contains no module data. Nothing was restored."

        restored: List[str] = []
        try:
            async with self.db.transaction():
                for module_name, module_data in modules.items():
                    restorer = getattr(self, f"_restore_{module_name}", None)
                    if restorer is None:
                        log.warning(f"Restore: no handler for module '{module_name}' — skipping.")
                        continue
                    await restorer(guild_id, module_data)
                    restored.append(module_name)
        except Exception as e:
            log.error(f"Restore rolled back for guild {guild_id}: {e}")
            return False, f"Restore failed and was rolled back: {e}"

        if not restored:
            return False, "No module data was restored (no handlers matched)."

        log.info(f"Restore complete for guild {guild_id}: {', '.join(restored)}")
        return True, f"Successfully restored {len(restored)} module(s): {', '.join(restored)}."

    # ── Restorers ─────────────────────────────────────────────────────────────

    async def _restore_infrastructure(self, guild_id: int, data: Dict):
        s = data.get("settings", {})
        if s:
            await self.db.execute(
                "INSERT INTO veyra_guild_settings (guild_id, setup_status, version_tracking) "
                "VALUES (?,?,?) ON CONFLICT(guild_id) DO UPDATE SET "
                "setup_status=excluded.setup_status, version_tracking=excluded.version_tracking",
                (guild_id, s.get("setup_status", "pending"), s.get("version_tracking", "1.0"))
            )
        for role in data.get("roles", []):
            await self.db.execute(
                "INSERT INTO veyra_roles (guild_id, role_type, role_id) VALUES (?,?,?) "
                "ON CONFLICT(guild_id, role_type) DO UPDATE SET role_id=excluded.role_id",
                (guild_id, role["role_type"], role["role_id"])
            )
        for ch in data.get("channels", []):
            await self.db.execute(
                "INSERT INTO veyra_channels (guild_id, channel_purpose, channel_id, category_id) "
                "VALUES (?,?,?,?) ON CONFLICT(guild_id, channel_purpose) DO UPDATE SET "
                "channel_id=excluded.channel_id, category_id=excluded.category_id",
                (guild_id, ch["channel_purpose"], ch["channel_id"], ch.get("category_id"))
            )
        log.info(f"Restore: infrastructure written for guild {guild_id}.")

    async def _restore_security(self, guild_id: int, data: Dict):
        s = data.get("settings", {})
        if s:
            await self.db.execute(
                "INSERT INTO veyra_security_settings "
                "(guild_id, lockdown_status, security_score, last_updated) "
                "VALUES (?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(guild_id) DO UPDATE SET "
                "lockdown_status=excluded.lockdown_status, security_score=excluded.security_score, "
                "last_updated=excluded.last_updated",
                (guild_id, s.get("lockdown_status", 0), s.get("security_score", 100))
            )
        for entry in data.get("whitelist", []):
            await self.db.execute(
                "INSERT INTO veyra_security_whitelist "
                "(guild_id, target_id, target_type, reason, added_by, timestamp) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(guild_id, target_id) DO UPDATE SET "
                "reason=excluded.reason, added_by=excluded.added_by",
                (guild_id, entry["target_id"], entry.get("target_type", "user"),
                 entry.get("reason", ""), entry.get("added_by", 0), time.time())
            )
        log.info(f"Restore: security written for guild {guild_id}.")

    async def _restore_support(self, guild_id: int, data: Dict):
        s = data.get("settings", {})
        if s:
            await self.db.execute(
                "INSERT INTO veyra_ticket_settings "
                "(guild_id, ticket_category_id, transcript_channel_id, staff_role_id) "
                "VALUES (?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET "
                "ticket_category_id=excluded.ticket_category_id, "
                "transcript_channel_id=excluded.transcript_channel_id, "
                "staff_role_id=excluded.staff_role_id",
                (guild_id, s.get("ticket_category_id"), s.get("transcript_channel_id"), s.get("staff_role_id"))
            )
        for sp in data.get("staff_performance", []):
            await self.db.execute(
                "INSERT INTO veyra_staff_performance "
                "(guild_id, user_id, tickets_claimed, tickets_closed, rating_sum, rating_count) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(guild_id, user_id) DO UPDATE SET "
                "tickets_claimed=excluded.tickets_claimed, tickets_closed=excluded.tickets_closed, "
                "rating_sum=excluded.rating_sum, rating_count=excluded.rating_count",
                (guild_id, sp["user_id"], sp.get("tickets_claimed", 0), sp.get("tickets_closed", 0),
                 sp.get("rating_sum", 0), sp.get("rating_count", 0))
            )
        log.info(f"Restore: support written for guild {guild_id}.")

    async def _restore_community(self, guild_id: int, data: Dict):
        s = data.get("settings", {})
        if s:
            await self.db.execute(
                "INSERT INTO veyra_community_settings "
                "(guild_id, welcome_channel_id, goodbye_channel_id, suggestion_channel_id, "
                "verification_channel_id, verified_role_id, birthday_channel_id, birthday_role_id) "
                "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET "
                "welcome_channel_id=excluded.welcome_channel_id, "
                "goodbye_channel_id=excluded.goodbye_channel_id, "
                "suggestion_channel_id=excluded.suggestion_channel_id, "
                "verification_channel_id=excluded.verification_channel_id, "
                "verified_role_id=excluded.verified_role_id, "
                "birthday_channel_id=excluded.birthday_channel_id, "
                "birthday_role_id=excluded.birthday_role_id",
                (guild_id, s.get("welcome_channel_id"), s.get("goodbye_channel_id"),
                 s.get("suggestion_channel_id"), s.get("verification_channel_id"),
                 s.get("verified_role_id"), s.get("birthday_channel_id"), s.get("birthday_role_id"))
            )
        log.info(f"Restore: community written for guild {guild_id}.")

    async def _restore_suggestions(self, guild_id: int, data: Dict):
        for sug in data.get("suggestions", []):
            await self.db.execute(
                "INSERT OR IGNORE INTO veyra_suggestions "
                "(suggestion_id, guild_id, user_id, content, status, upvotes, downvotes, timestamp) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (sug.get("suggestion_id"), guild_id, sug.get("user_id"),
                 sug.get("content", ""), sug.get("status", "pending"),
                 sug.get("upvotes", 0), sug.get("downvotes", 0), sug.get("timestamp", time.time()))
            )
        log.info(f"Restore: suggestions written for guild {guild_id}.")

    async def _restore_polls(self, guild_id: int, data: Dict):
        for poll in data.get("polls", []):
            await self.db.execute(
                "INSERT OR IGNORE INTO veyra_polls "
                "(poll_id, guild_id, question, options, ends_at, status) "
                "VALUES (?,?,?,?,?,?)",
                (poll.get("poll_id"), guild_id, poll.get("question", ""),
                 poll.get("options", "[]"), poll.get("ends_at", 0), poll.get("status", "closed"))
            )
        log.info(f"Restore: polls written for guild {guild_id}.")

    async def _restore_birthdays(self, guild_id: int, data: Dict):
        for b in data.get("birthdays", []):
            await self.db.execute(
                "INSERT INTO veyra_birthdays (guild_id, user_id, month, day, timezone) "
                "VALUES (?,?,?,?,?) ON CONFLICT(guild_id, user_id) DO UPDATE SET "
                "month=excluded.month, day=excluded.day, timezone=excluded.timezone",
                (guild_id, b["user_id"], b["month"], b["day"], b.get("timezone", "UTC"))
            )
        log.info(f"Restore: birthdays written for guild {guild_id}.")

    async def _restore_operations(self, guild_id: int, data: Dict):
        for key, value in data.get("settings", {}).items():
            await self.db.execute(
                "INSERT OR REPLACE INTO veyra_metadata (key, value) VALUES (?,?)",
                (key, str(value))
            )
        log.info(f"Restore: operations metadata written for guild {guild_id}.")
