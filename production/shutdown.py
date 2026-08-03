import asyncio
from core.logger import LoggerSystem
from production.task_manager import TaskSupervisor
from production.api_client import APIClient

log = LoggerSystem.get_logger("production")

class GracefulShutdown:
    """Ensures clean shutdown of all production resources."""
    
    @staticmethod
    async def execute(bot, task_supervisor: TaskSupervisor, api_client: APIClient):
        log.info("Initiating graceful shutdown sequence...")
        
        # 1. Stop background tasks
        if task_supervisor:
            await task_supervisor.stop_all()
            
        # 2. Close HTTP sessions
        if api_client:
            await api_client.close()
            
        # 3. Close Database
        if bot.db:
            await bot.db.close()
            
        log.info("Graceful shutdown sequence completed.")
