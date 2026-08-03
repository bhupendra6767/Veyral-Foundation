import time
from typing import List, Dict, Any, Optional
from core.database import DatabaseManager
from core.exceptions import ValidationError
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("support")

# Whitelist of allowed staff performance metric column suffixes.
_ALLOWED_METRICS: frozenset[str] = frozenset({"claimed", "closed"})

class TicketDatabase:
    """Manages the database expansion for the Support & Operations Platform."""
    
    def __init__(self, db: DatabaseManager):
        self.db = db

    async def init_schema(self):
        """Initializes tables required for the enterprise ticket engine."""
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_ticket_settings (
                guild_id INTEGER PRIMARY KEY,
                ticket_category_id INTEGER,
                transcript_channel_id INTEGER,
                staff_role_id INTEGER
            )
        ''')
        
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_tickets (
                ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                channel_id INTEGER,
                user_id INTEGER,
                department TEXT,
                status TEXT DEFAULT 'open',
                claimed_by INTEGER,
                created_at REAL,
                claimed_at REAL,
                closed_at REAL,
                priority TEXT DEFAULT 'normal'
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_ticket_transcripts (
                transcript_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id INTEGER,
                guild_id INTEGER,
                url TEXT,
                generated_at REAL
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_staff_performance (
                guild_id INTEGER,
                user_id INTEGER,
                tickets_claimed INTEGER DEFAULT 0,
                tickets_closed INTEGER DEFAULT 0,
                total_response_time REAL DEFAULT 0,
                total_resolution_time REAL DEFAULT 0,
                warnings INTEGER DEFAULT 0,
                rating_sum INTEGER DEFAULT 0,
                rating_count INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_ticket_notes (
                note_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id INTEGER,
                staff_id INTEGER,
                note TEXT,
                timestamp REAL
            )
        ''')

        await self.db.commit()
        log.info("Support schema initialized.")

    async def create_ticket(self, guild_id: int, channel_id: int, user_id: int, department: str) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_tickets (guild_id, channel_id, user_id, department, created_at) VALUES (?, ?, ?, ?, ?)",
            (guild_id, channel_id, user_id, department, time.time())
        )
        await self.db.commit()
        return cursor.lastrowid
        
    async def get_ticket(self, channel_id: int) -> tuple:
        return await self.db.fetchone("SELECT * FROM veyra_tickets WHERE channel_id = ?", (channel_id,))

    async def update_ticket_status(self, ticket_id: int, status: str, closed_at: float = None):
        if closed_at:
            await self.db.execute(
                "UPDATE veyra_tickets SET status = ?, closed_at = ? WHERE ticket_id = ?",
                (status, closed_at, ticket_id)
            )
        else:
            await self.db.execute(
                "UPDATE veyra_tickets SET status = ? WHERE ticket_id = ?",
                (status, ticket_id)
            )
        await self.db.commit()
        
    async def claim_ticket(self, ticket_id: int, staff_id: int):
        await self.db.execute(
            "UPDATE veyra_tickets SET claimed_by = ?, claimed_at = ? WHERE ticket_id = ?",
            (staff_id, time.time(), ticket_id)
        )
        await self.db.commit()

    async def add_staff_note(self, ticket_id: int, staff_id: int, note: str):
        await self.db.execute(
            "INSERT INTO veyra_ticket_notes (ticket_id, staff_id, note, timestamp) VALUES (?, ?, ?, ?)",
            (ticket_id, staff_id, note, time.time())
        )
        await self.db.commit()

    async def get_settings(self, guild_id: int) -> tuple:
        """Returns the ticket settings row for a guild, or None if not yet configured."""
        return await self.db.fetchone(
            "SELECT guild_id, ticket_category_id, transcript_channel_id, staff_role_id "
            "FROM veyra_ticket_settings WHERE guild_id=?",
            (guild_id,)
        )

    async def update_setting(self, guild_id: int, key: str, value):
        """Upserts a single ticket settings column for a guild."""
        allowed = {"ticket_category_id", "transcript_channel_id", "staff_role_id"}
        if key not in allowed:
            raise ValidationError(f"'{key}' is not a valid ticket setting key.")
        await self.db.execute(
            f"INSERT INTO veyra_ticket_settings (guild_id, {key}) VALUES (?, ?) "
            f"ON CONFLICT(guild_id) DO UPDATE SET {key}=excluded.{key}",
            (guild_id, value)
        )
        await self.db.commit()

    async def has_open_ticket(self, guild_id: int, user_id: int) -> bool:
        """Returns True if the user has any open ticket in this guild."""
        row = await self.db.fetchone(
            "SELECT ticket_id FROM veyra_tickets "
            "WHERE guild_id=? AND user_id=? AND status='open' LIMIT 1",
            (guild_id, user_id)
        )
        return row is not None

    async def has_open_ticket_for_department(
        self, guild_id: int, user_id: int, department: str
    ) -> bool:
        """Returns True if the user already has an open ticket for this specific department."""
        row = await self.db.fetchone(
            "SELECT ticket_id FROM veyra_tickets "
            "WHERE guild_id=? AND user_id=? AND department=? AND status='open' LIMIT 1",
            (guild_id, user_id, department)
        )
        return row is not None

    async def update_staff_performance(self, guild_id: int, user_id: int, metric: str, value: Any = 1):
        """Update a staff performance counter. Only whitelisted metric names are accepted."""
        if metric not in _ALLOWED_METRICS:
            raise ValidationError(
                f"'{metric}' is not a valid staff metric. "
                f"Allowed values: {sorted(_ALLOWED_METRICS)}"
            )
        # Column name is safe — it comes from the server-controlled whitelist above.
        await self.db.execute(
            f"INSERT INTO veyra_staff_performance (guild_id, user_id) VALUES (?, ?) "
            f"ON CONFLICT(guild_id, user_id) DO UPDATE SET tickets_{metric} = tickets_{metric} + ?",
            (guild_id, user_id, value)
        )
        await self.db.commit()
