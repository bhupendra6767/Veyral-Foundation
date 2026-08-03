from __future__ import annotations
from contextlib import asynccontextmanager
import aiosqlite
import time
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("system")

class DatabaseManager:
    """Async SQLite manager optimized for DisCloud with WAL and Foreign Keys."""
    def __init__(self, db_name: str):
        self.db_name = db_name
        self.conn: aiosqlite.Connection | None = None

    async def connect(self):
        self.conn = await aiosqlite.connect(self.db_name)
        # Performance optimizations for SQLite on limited resources
        await self.conn.execute("PRAGMA journal_mode=WAL;")
        await self.conn.execute("PRAGMA synchronous=NORMAL;")
        await self.conn.execute("PRAGMA foreign_keys=ON;")
        await self.conn.execute("PRAGMA busy_timeout=5000;")
        await self.conn.execute("PRAGMA auto_vacuum=INCREMENTAL;")
        await self.conn.commit()
        
        log.info(f"Database '{self.db_name}' connected (WAL/Foreign Keys enabled).")
        await self.init_schema()

    async def init_schema(self):
        """Initializes foundational schemas. Future modules will inject here."""
        await self.conn.execute('''
            CREATE TABLE IF NOT EXISTS veyra_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        ''')
        await self.conn.execute(
            "INSERT OR IGNORE INTO veyra_metadata (key, value) VALUES ('schema_version', '1')"
        )
        await self.conn.commit()
        log.info("Database foundation schema initialized.")

    async def close(self):
        if self.conn:
            await self.conn.close()
            log.info("Database connection closed gracefully.")

    def _require_connected(self):
        """Raises RuntimeError if the database connection has not been established."""
        if self.conn is None:
            raise RuntimeError(
                f"Database '{self.db_name}' is not connected. "
                "Ensure connect() is awaited before executing queries."
            )

    async def execute(self, query: str, parameters: tuple = ()) -> aiosqlite.Cursor:
        """Executes a query and returns the cursor."""
        self._require_connected()
        return await self.conn.execute(query, parameters)

    async def fetchone(self, query: str, parameters: tuple = ()):
        """Executes a query and fetches one result."""
        self._require_connected()
        async with self.conn.execute(query, parameters) as cursor:
            return await cursor.fetchone()

    async def fetchall(self, query: str, parameters: tuple = ()):
        """Executes a query and fetches all results."""
        self._require_connected()
        async with self.conn.execute(query, parameters) as cursor:
            return await cursor.fetchall()
            
    async def commit(self):
        """Commits the current transaction."""
        self._require_connected()
        await self.conn.commit()

    @asynccontextmanager
    async def transaction(self):
        """
        Async context manager for explicit transaction control.

        Commits on clean exit; rolls back automatically on any exception.

        Usage::

            async with db.transaction():
                await db.execute("INSERT ...")
                await db.execute("UPDATE ...")
            # committed here — or rolled back if an exception escaped
        """
        self._require_connected()
        try:
            yield self
            await self.conn.commit()
        except Exception:
            await self.conn.rollback()
            raise

    async def measure_latency(self) -> float:
        """Measures SQLite execution latency in ms."""
        if not self.conn:
            return -1.0
        start = time.perf_counter()
        async with self.conn.execute("SELECT 1"):
            pass
        return (time.perf_counter() - start) * 1000
