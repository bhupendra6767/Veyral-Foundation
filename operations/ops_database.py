import time
import json
from typing import List, Dict, Any, Optional
from core.database import DatabaseManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("operations")

class OperationsDatabase:
    """Manages the database expansion for the Operations Intelligence Platform."""
    
    def __init__(self, db: DatabaseManager):
        self.db = db

    async def init_schema(self):
        """Initializes tables required for the enterprise operations engine."""
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_system_metrics (
                metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                metric_type TEXT,
                value REAL,
                timestamp REAL
            )
        ''')
        
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_daily_reports (
                report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                report_type TEXT,
                report_data TEXT,
                generated_at REAL
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_recommendations (
                rec_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                recommendation_text TEXT,
                priority TEXT,
                status TEXT DEFAULT 'pending',
                generated_at REAL
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_health_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                cpu_usage REAL,
                ram_usage REAL,
                latency REAL,
                active_modules INTEGER,
                timestamp REAL
            )
        ''')

        await self.db.commit()
        log.info("Operations Intelligence schema initialized.")

    async def log_metric(self, guild_id: int, metric_type: str, value: float):
        await self.db.execute(
            "INSERT INTO veyra_system_metrics (guild_id, metric_type, value, timestamp) VALUES (?, ?, ?, ?)",
            (guild_id, metric_type, value, time.time())
        )
        await self.db.commit()

    async def get_metrics(self, guild_id: int, metric_type: str, limit: int = 100) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT value, timestamp FROM veyra_system_metrics WHERE guild_id = ? AND metric_type = ? ORDER BY timestamp DESC LIMIT ?",
            (guild_id, metric_type, limit)
        )

    async def save_report(self, guild_id: int, report_type: str, report_data: dict):
        await self.db.execute(
            "INSERT INTO veyra_daily_reports (guild_id, report_type, report_data, generated_at) VALUES (?, ?, ?, ?)",
            (guild_id, report_type, json.dumps(report_data), time.time())
        )
        await self.db.commit()

    async def save_recommendation(self, guild_id: int, recommendation_text: str, priority: str):
        # Prevent duplicate identical pending recommendations
        existing = await self.db.fetchone(
            "SELECT 1 FROM veyra_recommendations WHERE guild_id = ? AND recommendation_text = ? AND status = 'pending'",
            (guild_id, recommendation_text)
        )
        if not existing:
            await self.db.execute(
                "INSERT INTO veyra_recommendations (guild_id, recommendation_text, priority, generated_at) VALUES (?, ?, ?, ?)",
                (guild_id, recommendation_text, priority, time.time())
            )
            await self.db.commit()

    async def get_recommendations(self, guild_id: int, status: str = 'pending') -> List[tuple]:
        return await self.db.fetchall(
            "SELECT rec_id, recommendation_text, priority, generated_at FROM veyra_recommendations WHERE guild_id = ? AND status = ? ORDER BY generated_at DESC LIMIT 10",
            (guild_id, status)
        )

    async def save_health_snapshot(self, cpu: float, ram: float, latency: float, active_modules: int):
        await self.db.execute(
            "INSERT INTO veyra_health_snapshots (cpu_usage, ram_usage, latency, active_modules, timestamp) VALUES (?, ?, ?, ?, ?)",
            (cpu, ram, latency, active_modules, time.time())
        )
        await self.db.commit()
