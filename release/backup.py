import json
import time
from typing import Dict
from core.database import DatabaseManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("release")


class BackupSystem:
    """Handles backing up all guild configuration from every module into a serializable JSON format."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def create_backup(self, guild_id: int) -> Dict:
        """Reads all guild-specific tables and serializes them into a portable backup."""
        backup = {
            "version": "1.0.0-RC1",
            "timestamp": time.time(),
            "guild_id": guild_id,
            "modules": {},
        }

        serializers = [
            ("infrastructure", self._backup_infrastructure),
            ("security", self._backup_security),
            ("support", self._backup_support),
            ("community", self._backup_community),
            ("suggestions", self._backup_suggestions),
            ("polls", self._backup_polls),
            ("birthdays", self._backup_birthdays),
            ("operations", self._backup_operations),
        ]

        for module_name, fn in serializers:
            try:
                backup["modules"][module_name] = await fn(guild_id)
            except Exception as e:
                log.error(f"Backup: failed to serialize '{module_name}' for guild {guild_id}: {e}")
                backup["modules"][module_name] = {}

        total = sum(
            len(v) if isinstance(v, (dict, list)) else 1
            for v in backup["modules"].values()
        )
        log.info(f"Backup created for guild {guild_id}: {len(backup['modules'])} modules, ~{total} records.")
        return backup

    # ── Serializers ───────────────────────────────────────────────────────────

    async def _backup_infrastructure(self, guild_id: int) -> Dict:
        settings = await self.db.fetchone(
            "SELECT setup_status, version_tracking FROM veyra_guild_settings WHERE guild_id=?",
            (guild_id,)
        )
        roles = await self.db.fetchall(
            "SELECT role_type, role_id FROM veyra_roles WHERE guild_id=?", (guild_id,)
        )
        channels = await self.db.fetchall(
            "SELECT channel_purpose, channel_id, category_id FROM veyra_channels WHERE guild_id=?", (guild_id,)
        )
        return {
            "settings": {
                "setup_status": settings[0] if settings else "pending",
                "version_tracking": settings[1] if settings else "1.0",
            },
            "roles": [{"role_type": r[0], "role_id": r[1]} for r in (roles or [])],
            "channels": [
                {"channel_purpose": c[0], "channel_id": c[1], "category_id": c[2]}
                for c in (channels or [])
            ],
        }

    async def _backup_security(self, guild_id: int) -> Dict:
        sec = await self.db.fetchone(
            "SELECT lockdown_status, security_score FROM veyra_security_settings WHERE guild_id=?",
            (guild_id,)
        )
        whitelist = await self.db.fetchall(
            "SELECT target_id, target_type, reason, added_by FROM veyra_security_whitelist WHERE guild_id=?",
            (guild_id,)
        )
        return {
            "settings": {
                "lockdown_status": sec[0] if sec else 0,
                "security_score": sec[1] if sec else 100,
            },
            "whitelist": [
                {"target_id": w[0], "target_type": w[1], "reason": w[2], "added_by": w[3]}
                for w in (whitelist or [])
            ],
        }

    async def _backup_support(self, guild_id: int) -> Dict:
        row = await self.db.fetchone(
            "SELECT ticket_category_id, transcript_channel_id, staff_role_id "
            "FROM veyra_ticket_settings WHERE guild_id=?", (guild_id,)
        )
        staff = await self.db.fetchall(
            "SELECT user_id, tickets_claimed, tickets_closed, rating_sum, rating_count "
            "FROM veyra_staff_performance WHERE guild_id=?", (guild_id,)
        )
        return {
            "settings": {
                "ticket_category_id": row[0] if row else None,
                "transcript_channel_id": row[1] if row else None,
                "staff_role_id": row[2] if row else None,
            },
            "staff_performance": [
                {"user_id": s[0], "tickets_claimed": s[1], "tickets_closed": s[2],
                 "rating_sum": s[3], "rating_count": s[4]}
                for s in (staff or [])
            ],
        }

    async def _backup_community(self, guild_id: int) -> Dict:
        row = await self.db.fetchone(
            "SELECT welcome_channel_id, goodbye_channel_id, suggestion_channel_id, "
            "verification_channel_id, verified_role_id, birthday_channel_id, birthday_role_id "
            "FROM veyra_community_settings WHERE guild_id=?", (guild_id,)
        )
        return {
            "settings": {
                "welcome_channel_id": row[0] if row else None,
                "goodbye_channel_id": row[1] if row else None,
                "suggestion_channel_id": row[2] if row else None,
                "verification_channel_id": row[3] if row else None,
                "verified_role_id": row[4] if row else None,
                "birthday_channel_id": row[5] if row else None,
                "birthday_role_id": row[6] if row else None,
            }
        }

    async def _backup_suggestions(self, guild_id: int) -> Dict:
        rows = await self.db.fetchall(
            "SELECT suggestion_id, user_id, content, status, upvotes, downvotes, timestamp "
            "FROM veyra_suggestions WHERE guild_id=?", (guild_id,)
        )
        return {
            "suggestions": [
                {
                    "suggestion_id": r[0], "user_id": r[1], "content": r[2],
                    "status": r[3], "upvotes": r[4], "downvotes": r[5], "timestamp": r[6],
                }
                for r in (rows or [])
            ]
        }

    async def _backup_polls(self, guild_id: int) -> Dict:
        rows = await self.db.fetchall(
            "SELECT poll_id, question, options, ends_at, status "
            "FROM veyra_polls WHERE guild_id=?", (guild_id,)
        )
        return {
            "polls": [
                {
                    "poll_id": r[0], "question": r[1], "options": r[2],
                    "ends_at": r[3], "status": r[4],
                }
                for r in (rows or [])
            ]
        }

    async def _backup_birthdays(self, guild_id: int) -> Dict:
        rows = await self.db.fetchall(
            "SELECT user_id, month, day, timezone FROM veyra_birthdays WHERE guild_id=?",
            (guild_id,)
        )
        return {
            "birthdays": [
                {"user_id": r[0], "month": r[1], "day": r[2], "timezone": r[3]}
                for r in (rows or [])
            ]
        }

    async def _backup_operations(self, guild_id: int) -> Dict:
        rows = await self.db.fetchall(
            "SELECT key, value FROM veyra_metadata WHERE key LIKE ?",
            (f"ops:{guild_id}:%",)
        )
        return {"settings": {r[0]: r[1] for r in (rows or [])}}
