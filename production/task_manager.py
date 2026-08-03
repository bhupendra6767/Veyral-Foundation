import asyncio
import traceback
import time
from typing import Callable, Coroutine, Dict
from core.logger import LoggerSystem
from production.prod_database import ProductionDatabase

log = LoggerSystem.get_logger("production")

class TaskSupervisor:
    """Centralized task supervisor. Monitors schedulers and restarts failed background tasks."""
    
    def __init__(self, db: ProductionDatabase):
        self.db = db
        self.tasks: Dict[str, asyncio.Task] = {}
        self.factories: Dict[str, Callable[[], Coroutine]] = {}

    async def register_and_start(self, name: str, coro_factory: Callable[[], Coroutine]):
        """Registers a coroutine factory and starts the task."""
        self.factories[name] = coro_factory
        await self._start_task(name)

    async def _start_task(self, name: str):
        coro = self.factories[name]()
        task = asyncio.create_task(self._task_wrapper(name, coro))
        self.tasks[name] = task
        await self.db.update_task_health(name, "running")
        log.info(f"Task '{name}' started.")

    async def _task_wrapper(self, name: str, coro: Coroutine):
        try:
            await coro
            await self.db.update_task_health(name, "success")
        except asyncio.CancelledError:
            await self.db.update_task_health(name, "cancelled")
            log.info(f"Task '{name}' cancelled.")
        except Exception as e:
            err = traceback.format_exc()
            log.error(f"Task '{name}' crashed: {e}")
            await self.db.update_task_health(name, "error", str(e))
            
            # Auto-restart logic
            await asyncio.sleep(5) # Exponential backoff could be implemented here
            log.info(f"Auto-restarting task '{name}'...")
            asyncio.create_task(self._start_task(name))

    async def stop_all(self):
        """Gracefully cancels all supervised tasks."""
        for name, task in self.tasks.items():
            task.cancel()
        
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)
        log.info("All supervised tasks stopped.")

