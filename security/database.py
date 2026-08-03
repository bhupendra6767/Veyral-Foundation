import time
from typing import List, Dict, Any, Optional
from core.database import DatabaseManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("security")


class SecurityDatabase:
    """Manages the database expansion for the Veyra Shield Security Core."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def init_schema(self):
        """Initializes all tables required by the security engine."""

        # ── Core settings ──────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_security_settings (
                guild_id INTEGER PRIMARY KEY,
                lockdown_status BOOLEAN DEFAULT 0,
                security_score INTEGER DEFAULT 100,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_security_incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                type TEXT,
                target_id INTEGER,
                user_id INTEGER,
                reason TEXT,
                timestamp REAL
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_security_whitelist (
                guild_id INTEGER,
                target_id INTEGER,
                target_type TEXT,
                reason TEXT,
                added_by INTEGER,
                timestamp REAL,
                PRIMARY KEY (guild_id, target_id)
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_security_punishments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                user_id INTEGER,
                action TEXT,
                reason TEXT,
                timestamp REAL
            )
        ''')

        # ── AutoMod ────────────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_automod_settings (
                guild_id INTEGER,
                protection TEXT,
                enabled INTEGER DEFAULT 0,
                action TEXT DEFAULT 'delete',
                threshold INTEGER DEFAULT 5,
                timeout_duration INTEGER DEFAULT 300,
                warn_first INTEGER DEFAULT 1,
                PRIMARY KEY (guild_id, protection)
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_automod_ignores (
                guild_id INTEGER,
                protection TEXT,
                target_id INTEGER,
                target_type TEXT,
                PRIMARY KEY (guild_id, protection, target_id)
            )
        ''')

        # ── Warnings ───────────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                user_id INTEGER,
                moderator_id INTEGER,
                reason TEXT,
                timestamp REAL
            )
        ''')

        # ── Moderation history ─────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_mod_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                user_id INTEGER,
                moderator_id INTEGER,
                action TEXT,
                reason TEXT,
                duration_seconds INTEGER DEFAULT 0,
                timestamp REAL
            )
        ''')

        # ── Anti-raid ──────────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_raid_config (
                guild_id INTEGER PRIMARY KEY,
                join_rate_enabled INTEGER DEFAULT 1,
                join_rate_threshold INTEGER DEFAULT 10,
                join_rate_window INTEGER DEFAULT 10,
                min_account_age_days INTEGER DEFAULT 7,
                raid_mode_active INTEGER DEFAULT 0,
                auto_lockdown INTEGER DEFAULT 1,
                verification_lockdown INTEGER DEFAULT 0,
                last_raid REAL DEFAULT 0
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_join_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                user_id INTEGER,
                account_age_days REAL,
                timestamp REAL
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_user_threat_scores (
                guild_id INTEGER,
                user_id INTEGER,
                score INTEGER DEFAULT 0,
                last_updated REAL,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')

        # ── Logging channels ───────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_log_channels (
                guild_id INTEGER,
                event_type TEXT,
                channel_id INTEGER,
                PRIMARY KEY (guild_id, event_type)
            )
        ''')

        # ── Lockdown saved permissions ─────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_lockdown_saved (
                guild_id INTEGER,
                channel_id INTEGER,
                target_id INTEGER,
                target_type TEXT,
                allow_value INTEGER,
                deny_value INTEGER,
                PRIMARY KEY (guild_id, channel_id, target_id)
            )
        ''')

        await self.db.commit()
        log.info("Security schema initialized.")

    # ── Core settings ──────────────────────────────────────────────────────────

    async def get_settings(self, guild_id: int) -> dict:
        row = await self.db.fetchone(
            "SELECT lockdown_status, security_score FROM veyra_security_settings WHERE guild_id = ?",
            (guild_id,)
        )
        if not row:
            await self.db.execute(
                "INSERT INTO veyra_security_settings (guild_id) VALUES (?)", (guild_id,)
            )
            await self.db.commit()
            return {"lockdown_status": False, "security_score": 100}
        return {"lockdown_status": bool(row[0]), "security_score": row[1]}

    async def get_security_score(self, guild_id: int) -> int:
        return (await self.get_settings(guild_id)).get("security_score", 100)

    async def set_lockdown_status(self, guild_id: int, status: bool):
        await self.db.execute(
            "INSERT INTO veyra_security_settings (guild_id, lockdown_status) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET lockdown_status=excluded.lockdown_status, last_updated=CURRENT_TIMESTAMP",
            (guild_id, int(status))
        )
        await self.db.commit()

    async def update_security_score(self, guild_id: int, delta: int) -> int:
        current = await self.get_settings(guild_id)
        new_score = max(0, min(100, current["security_score"] + delta))
        await self.db.execute(
            "UPDATE veyra_security_settings SET security_score = ?, last_updated=CURRENT_TIMESTAMP WHERE guild_id = ?",
            (new_score, guild_id)
        )
        await self.db.commit()
        return new_score

    async def log_incident(self, guild_id: int, type: str, target_id: int, user_id: int, reason: str):
        await self.db.execute(
            "INSERT INTO veyra_security_incidents (guild_id, type, target_id, user_id, reason, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
            (guild_id, type, target_id, user_id, reason, time.time())
        )
        await self.db.commit()

    async def get_recent_incidents(self, guild_id: int, limit: int = 5) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT type, target_id, user_id, reason, timestamp FROM veyra_security_incidents "
            "WHERE guild_id = ? ORDER BY timestamp DESC LIMIT ?",
            (guild_id, limit)
        )

    async def get_last_incident(self, guild_id: int) -> Optional[tuple]:
        return await self.db.fetchone(
            "SELECT type, reason, timestamp FROM veyra_security_incidents WHERE guild_id = ? ORDER BY timestamp DESC LIMIT 1",
            (guild_id,)
        )

    async def log_punishment(self, guild_id: int, user_id: int, action: str, reason: str):
        await self.db.execute(
            "INSERT INTO veyra_security_punishments (guild_id, user_id, action, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
            (guild_id, user_id, action, reason, time.time())
        )
        await self.db.commit()

    async def add_whitelist(self, guild_id: int, target_id: int, target_type: str, reason: str, added_by: int):
        await self.db.execute(
            "INSERT INTO veyra_security_whitelist (guild_id, target_id, target_type, reason, added_by, timestamp) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(guild_id, target_id) DO UPDATE SET target_type=excluded.target_type, reason=excluded.reason, "
            "added_by=excluded.added_by, timestamp=excluded.timestamp",
            (guild_id, target_id, target_type, reason, added_by, time.time())
        )
        await self.db.commit()

    async def remove_whitelist(self, guild_id: int, target_id: int) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_security_whitelist WHERE guild_id = ? AND target_id = ?",
            (guild_id, target_id)
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def is_whitelisted(self, guild_id: int, target_id: int) -> bool:
        row = await self.db.fetchone(
            "SELECT 1 FROM veyra_security_whitelist WHERE guild_id = ? AND target_id = ?",
            (guild_id, target_id)
        )
        return bool(row)

    async def get_whitelist(self, guild_id: int) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT target_id, target_type, reason, added_by, timestamp FROM veyra_security_whitelist WHERE guild_id = ?",
            (guild_id,)
        )

    # ── AutoMod ────────────────────────────────────────────────────────────────

    PROTECTIONS = [
        "spam", "invite", "link", "discord_scam", "phishing",
        "mention_spam", "emoji_spam", "mass_ping", "caps",
        "unicode_abuse", "zalgo", "token_leak", "advertisement", "selfbot"
    ]

    DEFAULT_AUTOMOD = {
        "spam":          {"enabled": 0, "action": "timeout", "threshold": 5,  "timeout_duration": 300, "warn_first": 1},
        "invite":        {"enabled": 0, "action": "delete",  "threshold": 1,  "timeout_duration": 300, "warn_first": 1},
        "link":          {"enabled": 0, "action": "delete",  "threshold": 1,  "timeout_duration": 300, "warn_first": 1},
        "discord_scam":  {"enabled": 1, "action": "ban",     "threshold": 1,  "timeout_duration": 0,   "warn_first": 0},
        "phishing":      {"enabled": 1, "action": "ban",     "threshold": 1,  "timeout_duration": 0,   "warn_first": 0},
        "mention_spam":  {"enabled": 0, "action": "timeout", "threshold": 5,  "timeout_duration": 600, "warn_first": 1},
        "emoji_spam":    {"enabled": 0, "action": "delete",  "threshold": 15, "timeout_duration": 300, "warn_first": 1},
        "mass_ping":     {"enabled": 1, "action": "timeout", "threshold": 1,  "timeout_duration": 600, "warn_first": 0},
        "caps":          {"enabled": 0, "action": "delete",  "threshold": 70, "timeout_duration": 300, "warn_first": 1},
        "unicode_abuse": {"enabled": 0, "action": "delete",  "threshold": 50, "timeout_duration": 300, "warn_first": 1},
        "zalgo":         {"enabled": 0, "action": "delete",  "threshold": 1,  "timeout_duration": 300, "warn_first": 1},
        "token_leak":    {"enabled": 1, "action": "ban",     "threshold": 1,  "timeout_duration": 0,   "warn_first": 0},
        "advertisement": {"enabled": 0, "action": "delete",  "threshold": 1,  "timeout_duration": 300, "warn_first": 1},
        "selfbot":       {"enabled": 0, "action": "kick",    "threshold": 1,  "timeout_duration": 0,   "warn_first": 0},
    }

    async def get_automod_settings(self, guild_id: int) -> dict:
        rows = await self.db.fetchall(
            "SELECT protection, enabled, action, threshold, timeout_duration, warn_first "
            "FROM veyra_automod_settings WHERE guild_id = ?",
            (guild_id,)
        )
        result = {p: dict(self.DEFAULT_AUTOMOD[p]) for p in self.PROTECTIONS}
        for row in rows:
            protection, enabled, action, threshold, timeout_dur, warn_first = row
            if protection in result:
                result[protection] = {
                    "enabled": bool(enabled), "action": action,
                    "threshold": threshold, "timeout_duration": timeout_dur,
                    "warn_first": bool(warn_first)
                }
        return result

    async def set_automod_protection(self, guild_id: int, protection: str, **kwargs):
        defaults = self.DEFAULT_AUTOMOD.get(protection, {})
        existing = await self.db.fetchone(
            "SELECT enabled, action, threshold, timeout_duration, warn_first "
            "FROM veyra_automod_settings WHERE guild_id = ? AND protection = ?",
            (guild_id, protection)
        )
        if existing:
            cur = {"enabled": existing[0], "action": existing[1], "threshold": existing[2],
                   "timeout_duration": existing[3], "warn_first": existing[4]}
        else:
            cur = dict(defaults)
        cur.update(kwargs)
        await self.db.execute(
            "INSERT INTO veyra_automod_settings (guild_id, protection, enabled, action, threshold, timeout_duration, warn_first) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(guild_id, protection) DO UPDATE SET "
            "enabled=excluded.enabled, action=excluded.action, threshold=excluded.threshold, "
            "timeout_duration=excluded.timeout_duration, warn_first=excluded.warn_first",
            (guild_id, protection, int(cur.get("enabled", 0)), cur.get("action", "delete"),
             cur.get("threshold", 5), cur.get("timeout_duration", 300), int(cur.get("warn_first", 1)))
        )
        await self.db.commit()

    async def get_automod_ignores(self, guild_id: int, protection: str) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT target_id, target_type FROM veyra_automod_ignores WHERE guild_id = ? AND protection = ?",
            (guild_id, protection)
        )

    async def add_automod_ignore(self, guild_id: int, protection: str, target_id: int, target_type: str):
        await self.db.execute(
            "INSERT OR REPLACE INTO veyra_automod_ignores (guild_id, protection, target_id, target_type) VALUES (?, ?, ?, ?)",
            (guild_id, protection, target_id, target_type)
        )
        await self.db.commit()

    async def remove_automod_ignore(self, guild_id: int, protection: str, target_id: int) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_automod_ignores WHERE guild_id = ? AND protection = ? AND target_id = ?",
            (guild_id, protection, target_id)
        )
        await self.db.commit()
        return cursor.rowcount > 0

    # ── Warnings ───────────────────────────────────────────────────────────────

    async def add_warning(self, guild_id: int, user_id: int, moderator_id: int, reason: str) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_warnings (guild_id, user_id, moderator_id, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, reason, time.time())
        )
        await self.db.commit()
        return cursor.lastrowid

    async def get_warnings(self, guild_id: int, user_id: int) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT id, moderator_id, reason, timestamp FROM veyra_warnings "
            "WHERE guild_id = ? AND user_id = ? ORDER BY timestamp DESC",
            (guild_id, user_id)
        )

    async def get_warning_count(self, guild_id: int, user_id: int) -> int:
        row = await self.db.fetchone(
            "SELECT COUNT(*) FROM veyra_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        return row[0] if row else 0

    async def clear_warnings(self, guild_id: int, user_id: int) -> int:
        cursor = await self.db.execute(
            "DELETE FROM veyra_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        await self.db.commit()
        return cursor.rowcount

    async def get_guild_warning_count(self, guild_id: int) -> int:
        row = await self.db.fetchone(
            "SELECT COUNT(*) FROM veyra_warnings WHERE guild_id = ?", (guild_id,)
        )
        return row[0] if row else 0

    # ── Mod history ────────────────────────────────────────────────────────────

    async def log_mod_action(self, guild_id: int, user_id: int, moderator_id: int,
                             action: str, reason: str, duration_seconds: int = 0) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_mod_history (guild_id, user_id, moderator_id, action, reason, duration_seconds, timestamp) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, action, reason, duration_seconds, time.time())
        )
        await self.db.commit()
        return cursor.lastrowid

    async def get_mod_history(self, guild_id: int, user_id: int, limit: int = 10) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT action, moderator_id, reason, duration_seconds, timestamp FROM veyra_mod_history "
            "WHERE guild_id = ? AND user_id = ? ORDER BY timestamp DESC LIMIT ?",
            (guild_id, user_id, limit)
        )

    async def get_action_count(self, guild_id: int, action: str) -> int:
        row = await self.db.fetchone(
            "SELECT COUNT(*) FROM veyra_mod_history WHERE guild_id = ? AND action = ?",
            (guild_id, action)
        )
        return row[0] if row else 0

    async def get_recent_mod_actions(self, guild_id: int, limit: int = 5) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT action, user_id, moderator_id, reason, timestamp FROM veyra_mod_history "
            "WHERE guild_id = ? ORDER BY timestamp DESC LIMIT ?",
            (guild_id, limit)
        )

    # ── Anti-raid ──────────────────────────────────────────────────────────────

    async def get_raid_config(self, guild_id: int) -> dict:
        row = await self.db.fetchone(
            "SELECT join_rate_enabled, join_rate_threshold, join_rate_window, min_account_age_days, "
            "raid_mode_active, auto_lockdown, verification_lockdown, last_raid "
            "FROM veyra_raid_config WHERE guild_id = ?",
            (guild_id,)
        )
        if not row:
            await self.db.execute(
                "INSERT INTO veyra_raid_config (guild_id) VALUES (?)", (guild_id,)
            )
            await self.db.commit()
            return {"join_rate_enabled": True, "join_rate_threshold": 10, "join_rate_window": 10,
                    "min_account_age_days": 7, "raid_mode_active": False, "auto_lockdown": True,
                    "verification_lockdown": False, "last_raid": 0}
        return {
            "join_rate_enabled": bool(row[0]), "join_rate_threshold": row[1],
            "join_rate_window": row[2], "min_account_age_days": row[3],
            "raid_mode_active": bool(row[4]), "auto_lockdown": bool(row[5]),
            "verification_lockdown": bool(row[6]), "last_raid": row[7]
        }

    async def set_raid_config(self, guild_id: int, **kwargs):
        config = await self.get_raid_config(guild_id)
        config.update(kwargs)
        await self.db.execute(
            "INSERT INTO veyra_raid_config (guild_id, join_rate_enabled, join_rate_threshold, join_rate_window, "
            "min_account_age_days, raid_mode_active, auto_lockdown, verification_lockdown, last_raid) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(guild_id) DO UPDATE SET "
            "join_rate_enabled=excluded.join_rate_enabled, join_rate_threshold=excluded.join_rate_threshold, "
            "join_rate_window=excluded.join_rate_window, min_account_age_days=excluded.min_account_age_days, "
            "raid_mode_active=excluded.raid_mode_active, auto_lockdown=excluded.auto_lockdown, "
            "verification_lockdown=excluded.verification_lockdown, last_raid=excluded.last_raid",
            (guild_id, int(config["join_rate_enabled"]), config["join_rate_threshold"],
             config["join_rate_window"], config["min_account_age_days"], int(config["raid_mode_active"]),
             int(config["auto_lockdown"]), int(config["verification_lockdown"]), config["last_raid"])
        )
        await self.db.commit()

    async def log_join(self, guild_id: int, user_id: int, account_age_days: float):
        await self.db.execute(
            "INSERT INTO veyra_join_log (guild_id, user_id, account_age_days, timestamp) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, account_age_days, time.time())
        )
        await self.db.commit()

    async def get_recent_joins(self, guild_id: int, window_seconds: int) -> List[tuple]:
        cutoff = time.time() - window_seconds
        return await self.db.fetchall(
            "SELECT user_id, account_age_days, timestamp FROM veyra_join_log "
            "WHERE guild_id = ? AND timestamp > ? ORDER BY timestamp DESC",
            (guild_id, cutoff)
        )

    async def cleanup_old_joins(self, guild_id: int, max_age_seconds: int = 3600):
        cutoff = time.time() - max_age_seconds
        await self.db.execute(
            "DELETE FROM veyra_join_log WHERE guild_id = ? AND timestamp < ?",
            (guild_id, cutoff)
        )
        await self.db.commit()

    # ── Threat scores ──────────────────────────────────────────────────────────

    async def get_threat_score(self, guild_id: int, user_id: int) -> int:
        row = await self.db.fetchone(
            "SELECT score FROM veyra_user_threat_scores WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        return row[0] if row else 0

    async def update_threat_score(self, guild_id: int, user_id: int, delta: int) -> int:
        row = await self.db.fetchone(
            "SELECT score FROM veyra_user_threat_scores WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        current = row[0] if row else 0
        new_score = max(0, min(100, current + delta))
        await self.db.execute(
            "INSERT INTO veyra_user_threat_scores (guild_id, user_id, score, last_updated) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(guild_id, user_id) DO UPDATE SET score=excluded.score, last_updated=excluded.last_updated",
            (guild_id, user_id, new_score, time.time())
        )
        await self.db.commit()
        return new_score

    async def get_guild_threat_level(self, guild_id: int) -> int:
        """Returns overall guild threat level based on incident count and recent punishments."""
        row = await self.db.fetchone(
            "SELECT COUNT(*) FROM veyra_security_incidents WHERE guild_id = ? AND timestamp > ?",
            (guild_id, time.time() - 86400)  # last 24h
        )
        incident_count = row[0] if row else 0
        return min(100, incident_count * 5)

    # ── Logging channels ───────────────────────────────────────────────────────

    async def get_log_channel(self, guild_id: int, event_type: str) -> Optional[int]:
        row = await self.db.fetchone(
            "SELECT channel_id FROM veyra_log_channels WHERE guild_id = ? AND event_type = ?",
            (guild_id, event_type)
        )
        if row:
            return row[0]
        # Fall back to "all" catch-all channel
        row = await self.db.fetchone(
            "SELECT channel_id FROM veyra_log_channels WHERE guild_id = ? AND event_type = 'all'",
            (guild_id,)
        )
        return row[0] if row else None

    async def set_log_channel(self, guild_id: int, event_type: str, channel_id: int):
        await self.db.execute(
            "INSERT INTO veyra_log_channels (guild_id, event_type, channel_id) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, event_type) DO UPDATE SET channel_id=excluded.channel_id",
            (guild_id, event_type, channel_id)
        )
        await self.db.commit()

    async def remove_log_channel(self, guild_id: int, event_type: str) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_log_channels WHERE guild_id = ? AND event_type = ?",
            (guild_id, event_type)
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def get_all_log_channels(self, guild_id: int) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT event_type, channel_id FROM veyra_log_channels WHERE guild_id = ?",
            (guild_id,)
        )

    # ── Lockdown permissions ───────────────────────────────────────────────────

    async def save_lockdown_permissions(self, guild_id: int, channel_id: int,
                                        target_id: int, target_type: str,
                                        allow_value: int, deny_value: int):
        await self.db.execute(
            "INSERT INTO veyra_lockdown_saved (guild_id, channel_id, target_id, target_type, allow_value, deny_value) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(guild_id, channel_id, target_id) DO UPDATE SET "
            "allow_value=excluded.allow_value, deny_value=excluded.deny_value",
            (guild_id, channel_id, target_id, target_type, allow_value, deny_value)
        )

    async def get_lockdown_saved(self, guild_id: int) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT channel_id, target_id, target_type, allow_value, deny_value FROM veyra_lockdown_saved WHERE guild_id = ?",
            (guild_id,)
        )

    async def clear_lockdown_saved(self, guild_id: int):
        await self.db.execute(
            "DELETE FROM veyra_lockdown_saved WHERE guild_id = ?", (guild_id,)
        )
        await self.db.commit()
