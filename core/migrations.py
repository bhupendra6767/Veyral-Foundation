"""
Database migration system for Veyra Enterprise.

Migrations are numbered, additive-only (no destructive changes), and run
automatically on bot startup. Each migration is applied exactly once and
recorded in `veyra_schema_migrations`.
"""
from __future__ import annotations
import time
from typing import TYPE_CHECKING
from core.logger import LoggerSystem

if TYPE_CHECKING:
    from core.database import DatabaseManager

log = LoggerSystem.get_logger("system")

# ── Migration registry ─────────────────────────────────────────────────────────
# Format: (version: int, description: str, sql_statements: list[str])
# Rules:
#   - versions must be monotonically increasing integers
#   - never remove or alter an existing migration
#   - never use DROP TABLE / DROP COLUMN / TRUNCATE (no destructive ops)
#   - each statement is executed individually; keep them idempotent where possible

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        "Foundation schema version tracking table",
        [
            """CREATE TABLE IF NOT EXISTS veyra_schema_migrations (
                version     INTEGER PRIMARY KEY,
                description TEXT    NOT NULL,
                applied_at  REAL    NOT NULL
            )"""
        ],
    ),
    # ── Add future migrations here ──────────────────────────────────────────
    # Example:
    # (
    #     2,
    #     "Add index on veyra_tickets.guild_id",
    #     ["CREATE INDEX IF NOT EXISTS idx_tickets_guild ON veyra_tickets (guild_id)"],
    # ),
]


async def run_migrations(db: "DatabaseManager") -> int:
    """
    Applies all pending migrations against the connected database.

    Returns the number of migrations applied in this call (0 if already
    up to date).
    """
    db._require_connected()

    # Bootstrap: ensure the migrations tracking table itself exists.
    await db.conn.execute(
        """CREATE TABLE IF NOT EXISTS veyra_schema_migrations (
               version     INTEGER PRIMARY KEY,
               description TEXT    NOT NULL,
               applied_at  REAL    NOT NULL
           )"""
    )
    await db.conn.commit()

    # Determine the highest applied version.
    cursor = await db.conn.execute(
        "SELECT COALESCE(MAX(version), 0) FROM veyra_schema_migrations"
    )
    row = await cursor.fetchone()
    current_version: int = row[0] if row else 0

    applied = 0
    for version, description, statements in MIGRATIONS:
        if version <= current_version:
            continue

        log.info(f"[migrations] Applying migration v{version}: {description}")
        try:
            for sql in statements:
                await db.conn.execute(sql)
            await db.conn.execute(
                "INSERT INTO veyra_schema_migrations (version, description, applied_at) "
                "VALUES (?, ?, ?)",
                (version, description, time.time()),
            )
            await db.conn.commit()
            applied += 1
            log.info(f"[migrations] v{version} applied successfully.")
        except Exception as e:
            await db.conn.rollback()
            log.error(f"[migrations] v{version} FAILED — rolling back: {e}")
            raise RuntimeError(f"Migration v{version} failed: {e}") from e

    if applied == 0:
        log.info(f"[migrations] Schema is up to date (version {current_version}).")
    else:
        log.info(
            f"[migrations] Applied {applied} migration(s). "
            f"Schema now at version {current_version + applied}."
        )

    return applied
