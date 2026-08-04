from core.database import DatabaseManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("system")

class InfrastructureDatabase:
    """Manages the database expansion for the infrastructure engine."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def init_schema(self):
        """Initializes tables required for infrastructure and server tracking."""
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_guild_settings (
                guild_id INTEGER PRIMARY KEY,
                setup_status TEXT DEFAULT 'pending',
                version_tracking TEXT DEFAULT '1.0',
                last_repaired TIMESTAMP
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_roles (
                guild_id INTEGER,
                role_type TEXT,
                role_id INTEGER,
                PRIMARY KEY (guild_id, role_type)
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_channels (
                guild_id INTEGER,
                channel_purpose TEXT,
                channel_id INTEGER,
                category_id INTEGER,
                PRIMARY KEY (guild_id, channel_purpose)
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_panels (
                guild_id INTEGER,
                panel_type TEXT,
                channel_id INTEGER,
                message_id INTEGER,
                PRIMARY KEY (guild_id, panel_type)
            )
        ''')

        await self.db.commit()
        log.info("Infrastructure schema initialized.")

    # ── Guild settings ────────────────────────────────────────────────────────

    async def set_guild_setup_status(self, guild_id: int, status: str):
        await self.db.execute(
            "INSERT INTO veyra_guild_settings (guild_id, setup_status) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET setup_status=excluded.setup_status",
            (guild_id, status)
        )
        await self.db.commit()

    async def get_guild_setup_status(self, guild_id: int) -> str:
        row = await self.db.fetchone(
            "SELECT setup_status FROM veyra_guild_settings WHERE guild_id = ?", (guild_id,)
        )
        return row[0] if row else "pending"

    async def update_last_repaired(self, guild_id: int):
        await self.db.execute(
            "INSERT INTO veyra_guild_settings (guild_id, last_repaired) VALUES (?, CURRENT_TIMESTAMP) "
            "ON CONFLICT(guild_id) DO UPDATE SET last_repaired=CURRENT_TIMESTAMP",
            (guild_id,)
        )
        await self.db.commit()

    # ── Roles ─────────────────────────────────────────────────────────────────

    async def register_role(self, guild_id: int, role_type: str, role_id: int):
        await self.db.execute(
            "INSERT INTO veyra_roles (guild_id, role_type, role_id) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, role_type) DO UPDATE SET role_id=excluded.role_id",
            (guild_id, role_type, role_id)
        )
        await self.db.commit()

    async def get_role(self, guild_id: int, role_type: str) -> int | None:
        row = await self.db.fetchone(
            "SELECT role_id FROM veyra_roles WHERE guild_id = ? AND role_type = ?",
            (guild_id, role_type)
        )
        return row[0] if row else None

    async def get_all_roles(self, guild_id: int) -> list[tuple[str, int]]:
        return await self.db.fetchall(
            "SELECT role_type, role_id FROM veyra_roles WHERE guild_id = ?", (guild_id,)
        )

    # ── Channels ──────────────────────────────────────────────────────────────

    async def register_channel(self, guild_id: int, channel_purpose: str, channel_id: int, category_id: int | None = None):
        await self.db.execute(
            "INSERT INTO veyra_channels (guild_id, channel_purpose, channel_id, category_id) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(guild_id, channel_purpose) DO UPDATE SET channel_id=excluded.channel_id, category_id=excluded.category_id",
            (guild_id, channel_purpose, channel_id, category_id)
        )
        await self.db.commit()

    async def get_channel(self, guild_id: int, channel_purpose: str) -> int | None:
        row = await self.db.fetchone(
            "SELECT channel_id FROM veyra_channels WHERE guild_id = ? AND channel_purpose = ?",
            (guild_id, channel_purpose)
        )
        return row[0] if row else None

    async def get_all_channels(self, guild_id: int) -> list[tuple[str, int, int]]:
        return await self.db.fetchall(
            "SELECT channel_purpose, channel_id, category_id FROM veyra_channels WHERE guild_id = ?",
            (guild_id,)
        )

    # ── Panels ────────────────────────────────────────────────────────────────

    async def register_panel(self, guild_id: int, panel_type: str, channel_id: int, message_id: int):
        await self.db.execute(
            "INSERT INTO veyra_panels (guild_id, panel_type, channel_id, message_id) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(guild_id, panel_type) DO UPDATE SET channel_id=excluded.channel_id, message_id=excluded.message_id",
            (guild_id, panel_type, channel_id, message_id)
        )
        await self.db.commit()

    async def get_panel(self, guild_id: int, panel_type: str) -> tuple | None:
        return await self.db.fetchone(
            "SELECT channel_id, message_id FROM veyra_panels WHERE guild_id = ? AND panel_type = ?",
            (guild_id, panel_type)
        )

    async def clear_panel(self, guild_id: int, panel_type: str):
        await self.db.execute(
            "DELETE FROM veyra_panels WHERE guild_id = ? AND panel_type = ?",
            (guild_id, panel_type)
        )
        await self.db.commit()

    # ── Reset ─────────────────────────────────────────────────────────────────

    async def delete_all_guild_data(self, guild_id: int) -> int:
        """Removes all Veyra-tracked records for a guild (used by /reset) and returns total cleared count."""
        tables = [
            "veyra_roles",
            "veyra_channels",
            "veyra_panels",
            "veyra_security_settings",
            "veyra_security_incidents",
            "veyra_security_whitelist",
            "veyra_security_punishments",
            "veyra_automod_settings",
            "veyra_automod_ignores",
            "veyra_warnings",
            "veyra_mod_history",
            "veyra_raid_config",
            "veyra_join_log",
            "veyra_user_threat_scores",
            "veyra_log_channels",
            "veyra_lockdown_saved",
            "veyra_community_settings",
            "veyra_verification_logs",
            "veyra_suggestions",
            "veyra_polls",
            "veyra_birthdays",
            "veyra_member_activity",
            "veyra_ticket_settings",
            "veyra_tickets",
            "veyra_ticket_transcripts",
            "veyra_staff_performance",
            "veyra_content_sources",
            "veyra_published_content",
            "veyra_content_routing",
            "veyra_content_stats",
            "veyra_youtube_channels",
            "veyra_reddit_feeds",
            "veyra_github_repos",
            "veyra_mc_servers",
            "veyra_system_metrics",
            "veyra_daily_reports",
            "veyra_recommendations",
            "veyra_guild_settings"
        ]

        dependent_tables = [
            ("veyra_suggestion_votes", "suggestion_id", "veyra_suggestions"),
            ("veyra_poll_votes", "poll_id", "veyra_polls"),
            ("veyra_ticket_notes", "ticket_id", "veyra_tickets"),
        ]

        total_cleared = 0

        # Count records in direct tables
        for table in tables:
            try:
                row = await self.db.fetchone(f"SELECT COUNT(*) FROM {table} WHERE guild_id = ?", (guild_id,))
                if row:
                    total_cleared += row[0]
            except Exception as e:
                log.warning(f"[InfraDB] Could not count records in {table}: {e}")

        # Count records in dependent tables
        for table, col, parent in dependent_tables:
            try:
                row = await self.db.fetchone(
                    f"SELECT COUNT(*) FROM {table} WHERE {col} IN (SELECT {col} FROM {parent} WHERE guild_id = ?)",
                    (guild_id,)
                )
                if row:
                    total_cleared += row[0]
            except Exception as e:
                log.warning(f"[InfraDB] Could not count records in {table}: {e}")

        # Delete dependent tables first to maintain constraint ordering
        for table, col, parent in dependent_tables:
            try:
                await self.db.execute(
                    f"DELETE FROM {table} WHERE {col} IN (SELECT {col} FROM {parent} WHERE guild_id = ?)",
                    (guild_id,)
                )
            except Exception as e:
                log.warning(f"[InfraDB] Could not delete from dependent table {table}: {e}")

        # Delete from direct tables
        for table in tables:
            try:
                await self.db.execute(f"DELETE FROM {table} WHERE guild_id = ?", (guild_id,))
            except Exception as e:
                log.warning(f"[InfraDB] Could not delete from table {table}: {e}")

        await self.db.commit()
        log.info(f"[InfraDB] All guild data deleted for guild {guild_id}. Total records cleared: {total_cleared}")
        return total_cleared
