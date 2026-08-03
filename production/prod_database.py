import time
import json
from typing import List, Dict, Any, Optional
from core.database import DatabaseManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("production")

class ProductionDatabase:
    """Manages the database expansion for the Production Engine."""
    
    def __init__(self, db: DatabaseManager):
        self.db = db

    async def init_schema(self):
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_performance_metrics (
                metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
                latency_ms REAL,
                timestamp REAL
            )
        ''')
        
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_task_health (
                task_name TEXT PRIMARY KEY,
                status TEXT,
                last_heartbeat REAL,
                restart_count INTEGER DEFAULT 0,
                last_success REAL,
                last_failure REAL,
                failure_reason TEXT
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_migration_history (
                migration_id INTEGER PRIMARY KEY AUTOINCREMENT,
                version INTEGER,
                description TEXT,
                applied_at REAL
            )
        ''')

        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_system_reports (
                report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
                details TEXT,
                timestamp REAL
            )
        ''')

        await self.db.commit()
        log.info("Production Infrastructure schema initialized.")

    async def log_performance(self, p_type: str, latency_ms: float):
        await self.db.execute(
            "INSERT INTO veyra_performance_metrics (type, latency_ms, timestamp) VALUES (?, ?, ?)",
            (p_type, latency_ms, time.time())
        )
        await self.db.commit()

    async def update_task_health(self, task_name: str, status: str, failure_reason: str = None):
        now = time.time()
        
        row = await self.db.fetchone("SELECT 1 FROM veyra_task_health WHERE task_name = ?", (task_name,))
        if not row:
            await self.db.execute(
                "INSERT INTO veyra_task_health (task_name, status, last_heartbeat) VALUES (?, ?, ?)",
                (task_name, status, now)
            )
        else:
            if status == "error":
                await self.db.execute(
                    "UPDATE veyra_task_health SET status = ?, restart_count = restart_count + 1, last_failure = ?, failure_reason = ?, last_heartbeat = ? WHERE task_name = ?",
                    (status, now, failure_reason, now, task_name)
                )
            elif status == "success":
                await self.db.execute(
                    "UPDATE veyra_task_health SET status = ?, last_success = ?, last_heartbeat = ? WHERE task_name = ?",
                    (status, now, now, task_name)
                )
            else:
                await self.db.execute(
                    "UPDATE veyra_task_health SET status = ?, last_heartbeat = ? WHERE task_name = ?",
                    (status, now, task_name)
                )
        await self.db.commit()

    async def get_task_health(self) -> List[tuple]:
        return await self.db.fetchall("SELECT * FROM veyra_task_health")

    async def save_report(self, report_type: str, details: dict):
        await self.db.execute(
            "INSERT INTO veyra_system_reports (type, details, timestamp) VALUES (?, ?, ?)",
            (report_type, json.dumps(details), time.time())
        )
        await self.db.commit()
