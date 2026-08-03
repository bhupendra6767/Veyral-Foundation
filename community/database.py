import json
import time
from typing import List, Dict, Any, Optional
from core.database import DatabaseManager
from core.exceptions import ValidationError
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")

# Whitelist of column names allowed in update_setting.
_ALLOWED_SETTINGS: frozenset[str] = frozenset({
    "welcome_channel_id",
    "goodbye_channel_id",
    "suggestion_channel_id",
    "verification_channel_id",
    "verified_role_id",
    "birthday_channel_id",
    "birthday_role_id",
})


class CommunityDatabase:
    """Manages the database expansion for the Community Experience Platform."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def init_schema(self):
        """Initializes tables required for the community engine."""
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_community_settings (
                guild_id INTEGER PRIMARY KEY,
                welcome_channel_id INTEGER,
                goodbye_channel_id INTEGER,
                suggestion_channel_id INTEGER,
                verification_channel_id INTEGER,
                verified_role_id INTEGER,
                birthday_channel_id INTEGER,
                birthday_role_id INTEGER
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_verification_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                user_id INTEGER,
                status TEXT,
                timestamp REAL
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_suggestions (
                suggestion_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                user_id INTEGER,
                content TEXT,
                message_id INTEGER,
                status TEXT DEFAULT 'pending',
                upvotes INTEGER DEFAULT 0,
                downvotes INTEGER DEFAULT 0,
                timestamp REAL,
                reason TEXT
            )
        ''')
        # Migration: add reason column if it doesn't exist yet (safe on existing DBs)
        try:
            await self.db.execute("ALTER TABLE veyra_suggestions ADD COLUMN reason TEXT")
        except Exception:
            pass  # Column already exists

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_suggestion_votes (
                suggestion_id INTEGER,
                user_id INTEGER,
                vote_type TEXT,
                PRIMARY KEY (suggestion_id, user_id)
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_polls (
                poll_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                channel_id INTEGER,
                message_id INTEGER,
                question TEXT,
                options TEXT,
                ends_at REAL,
                status TEXT DEFAULT 'active'
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_poll_votes (
                poll_id INTEGER,
                user_id INTEGER,
                option_index INTEGER,
                PRIMARY KEY (poll_id, user_id)
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_birthdays (
                guild_id INTEGER,
                user_id INTEGER,
                month INTEGER,
                day INTEGER,
                timezone TEXT DEFAULT 'UTC',
                announced_year INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_member_activity (
                guild_id INTEGER,
                user_id INTEGER,
                messages_sent INTEGER DEFAULT 0,
                voice_minutes INTEGER DEFAULT 0,
                last_seen REAL,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')

        await self.db.commit()
        log.info("Community schema initialized.")

    # ── Settings ──────────────────────────────────────────────────────────────

    async def get_settings(self, guild_id: int) -> dict:
        row = await self.db.fetchone(
            "SELECT welcome_channel_id, goodbye_channel_id, suggestion_channel_id, "
            "verification_channel_id, verified_role_id, birthday_channel_id, birthday_role_id "
            "FROM veyra_community_settings WHERE guild_id = ?",
            (guild_id,)
        )
        if not row:
            await self.db.execute(
                "INSERT OR IGNORE INTO veyra_community_settings (guild_id) VALUES (?)",
                (guild_id,)
            )
            await self.db.commit()
            return {k: None for k in (
                "welcome_channel_id", "goodbye_channel_id", "suggestion_channel_id",
                "verification_channel_id", "verified_role_id",
                "birthday_channel_id", "birthday_role_id",
            )}
        return {
            "welcome_channel_id": row[0],
            "goodbye_channel_id": row[1],
            "suggestion_channel_id": row[2],
            "verification_channel_id": row[3],
            "verified_role_id": row[4],
            "birthday_channel_id": row[5],
            "birthday_role_id": row[6],
        }

    async def update_setting(self, guild_id: int, key: str, value: Any):
        """Update a single community setting. Only whitelisted column names are accepted."""
        if key not in _ALLOWED_SETTINGS:
            raise ValidationError(
                f"'{key}' is not a valid community setting. "
                f"Allowed keys: {sorted(_ALLOWED_SETTINGS)}"
            )
        await self.db.execute(
            f"INSERT INTO veyra_community_settings (guild_id, {key}) VALUES (?, ?) "
            f"ON CONFLICT(guild_id) DO UPDATE SET {key}=excluded.{key}",
            (guild_id, value)
        )
        await self.db.commit()

    # ── Verification ──────────────────────────────────────────────────────────

    async def log_verification(self, guild_id: int, user_id: int, status: str):
        await self.db.execute(
            "INSERT INTO veyra_verification_logs (guild_id, user_id, status, timestamp) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, status, time.time())
        )
        await self.db.commit()

    async def has_been_verified(self, guild_id: int, user_id: int) -> bool:
        """Returns True if this user has a successful verification log entry."""
        row = await self.db.fetchone(
            "SELECT id FROM veyra_verification_logs WHERE guild_id=? AND user_id=? AND status='success' LIMIT 1",
            (guild_id, user_id)
        )
        return row is not None

    # ── Suggestions ───────────────────────────────────────────────────────────

    async def create_suggestion(self, guild_id: int, user_id: int, content: str) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_suggestions (guild_id, user_id, content, timestamp) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, content, time.time())
        )
        await self.db.commit()
        return cursor.lastrowid

    async def update_suggestion(self, suggestion_id: int, message_id: int):
        await self.db.execute(
            "UPDATE veyra_suggestions SET message_id = ? WHERE suggestion_id = ?",
            (message_id, suggestion_id)
        )
        await self.db.commit()

    async def resolve_suggestion(self, suggestion_id: int, status: str, reason: str | None = None):
        await self.db.execute(
            "UPDATE veyra_suggestions SET status = ?, reason = ? WHERE suggestion_id = ?",
            (status, reason, suggestion_id)
        )
        await self.db.commit()

    async def get_suggestion(self, suggestion_id: int) -> Optional[tuple]:
        return await self.db.fetchone(
            "SELECT * FROM veyra_suggestions WHERE suggestion_id = ?",
            (suggestion_id,)
        )

    async def get_suggestion_by_message(self, message_id: int) -> Optional[tuple]:
        return await self.db.fetchone(
            "SELECT * FROM veyra_suggestions WHERE message_id = ?",
            (message_id,)
        )

    async def cast_suggestion_vote(
        self, suggestion_id: int, user_id: int, vote_type: str
    ) -> tuple[str | None, str]:
        """
        Records or toggles a vote. Returns (previous_vote, new_vote).
        new_vote is None if the vote was removed (toggle off).
        """
        row = await self.db.fetchone(
            "SELECT vote_type FROM veyra_suggestion_votes WHERE suggestion_id=? AND user_id=?",
            (suggestion_id, user_id)
        )
        prev = row[0] if row else None

        if prev == vote_type:
            # Toggle off
            await self.db.execute(
                "DELETE FROM veyra_suggestion_votes WHERE suggestion_id=? AND user_id=?",
                (suggestion_id, user_id)
            )
            col = "upvotes" if vote_type == "up" else "downvotes"
            await self.db.execute(
                f"UPDATE veyra_suggestions SET {col} = MAX(0, {col} - 1) WHERE suggestion_id=?",
                (suggestion_id,)
            )
            await self.db.commit()
            return prev, None
        else:
            # Switch or new vote
            await self.db.execute(
                "INSERT INTO veyra_suggestion_votes (suggestion_id, user_id, vote_type) VALUES (?,?,?) "
                "ON CONFLICT(suggestion_id, user_id) DO UPDATE SET vote_type=excluded.vote_type",
                (suggestion_id, user_id, vote_type)
            )
            if prev:
                # Remove old vote count
                prev_col = "upvotes" if prev == "up" else "downvotes"
                await self.db.execute(
                    f"UPDATE veyra_suggestions SET {prev_col} = MAX(0, {prev_col} - 1) WHERE suggestion_id=?",
                    (suggestion_id,)
                )
            new_col = "upvotes" if vote_type == "up" else "downvotes"
            await self.db.execute(
                f"UPDATE veyra_suggestions SET {new_col} = {new_col} + 1 WHERE suggestion_id=?",
                (suggestion_id,)
            )
            await self.db.commit()
            return prev, vote_type

    # ── Polls ─────────────────────────────────────────────────────────────────

    async def create_poll(
        self, guild_id: int, channel_id: int, question: str,
        options: list[str], ends_at: float
    ) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_polls (guild_id, channel_id, question, options, ends_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (guild_id, channel_id, question, json.dumps(options), ends_at)
        )
        await self.db.commit()
        return cursor.lastrowid

    async def set_poll_message(self, poll_id: int, message_id: int):
        await self.db.execute(
            "UPDATE veyra_polls SET message_id=? WHERE poll_id=?",
            (message_id, poll_id)
        )
        await self.db.commit()

    async def get_poll(self, poll_id: int) -> Optional[tuple]:
        return await self.db.fetchone(
            "SELECT * FROM veyra_polls WHERE poll_id=?", (poll_id,)
        )

    async def get_active_polls(self, guild_id: int) -> list:
        return await self.db.fetchall(
            "SELECT * FROM veyra_polls WHERE guild_id=? AND status='active'", (guild_id,)
        )

    async def close_poll(self, poll_id: int):
        await self.db.execute(
            "UPDATE veyra_polls SET status='closed' WHERE poll_id=?", (poll_id,)
        )
        await self.db.commit()

    async def cast_poll_vote(
        self, poll_id: int, user_id: int, option_index: int
    ) -> tuple[int | None, int]:
        """Records or changes a vote. Returns (previous_option, new_option)."""
        row = await self.db.fetchone(
            "SELECT option_index FROM veyra_poll_votes WHERE poll_id=? AND user_id=?",
            (poll_id, user_id)
        )
        prev = row[0] if row else None
        await self.db.execute(
            "INSERT INTO veyra_poll_votes (poll_id, user_id, option_index) VALUES (?,?,?) "
            "ON CONFLICT(poll_id, user_id) DO UPDATE SET option_index=excluded.option_index",
            (poll_id, user_id, option_index)
        )
        await self.db.commit()
        return prev, option_index

    async def get_poll_results(self, poll_id: int) -> dict[int, int]:
        """Returns {option_index: vote_count}."""
        rows = await self.db.fetchall(
            "SELECT option_index, COUNT(*) FROM veyra_poll_votes WHERE poll_id=? GROUP BY option_index",
            (poll_id,)
        )
        return {r[0]: r[1] for r in (rows or [])}

    async def get_poll_total_votes(self, poll_id: int) -> int:
        row = await self.db.fetchone(
            "SELECT COUNT(*) FROM veyra_poll_votes WHERE poll_id=?", (poll_id,)
        )
        return row[0] if row else 0

    # ── Birthdays ─────────────────────────────────────────────────────────────

    async def get_todays_birthdays(self, month: int, day: int) -> list:
        """Returns all (guild_id, user_id) pairs with a birthday today that haven't been announced this year."""
        import datetime
        current_year = datetime.datetime.now().year
        return await self.db.fetchall(
            "SELECT guild_id, user_id FROM veyra_birthdays "
            "WHERE month=? AND day=? AND announced_year != ?",
            (month, day, current_year)
        )

    async def mark_birthday_announced(self, guild_id: int, user_id: int):
        import datetime
        await self.db.execute(
            "UPDATE veyra_birthdays SET announced_year=? WHERE guild_id=? AND user_id=?",
            (datetime.datetime.now().year, guild_id, user_id)
        )
        await self.db.commit()

    # ── Activity ──────────────────────────────────────────────────────────────

    async def record_activity(
        self, guild_id: int, user_id: int,
        message_count: int = 0, voice_minutes: int = 0
    ):
        await self.db.execute(
            '''
            INSERT INTO veyra_member_activity (guild_id, user_id, messages_sent, voice_minutes, last_seen)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET
                messages_sent = messages_sent + excluded.messages_sent,
                voice_minutes = voice_minutes + excluded.voice_minutes,
                last_seen = excluded.last_seen
            ''',
            (guild_id, user_id, message_count, voice_minutes, time.time())
        )
        await self.db.commit()

    async def get_top_members(self, guild_id: int, limit: int = 10) -> list:
        return await self.db.fetchall(
            "SELECT user_id, messages_sent, voice_minutes FROM veyra_member_activity "
            "WHERE guild_id=? ORDER BY messages_sent DESC LIMIT ?",
            (guild_id, limit)
        )
