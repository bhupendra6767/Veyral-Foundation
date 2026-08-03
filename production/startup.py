import os
import sys
from core.logger import LoggerSystem
from production.prod_database import ProductionDatabase

log = LoggerSystem.get_logger("production")

class StartupValidator:
    """Validates environment and dependencies before bot startup."""
    
    @staticmethod
    async def run_checks(db: ProductionDatabase):
        log.info("Running pre-startup production validation...")
        errors = []
        
        # 1. Environment
        if not os.getenv("DISCORD_TOKEN"):
            errors.append("DISCORD_TOKEN environment variable is missing.")
            
        # 2. Database validation
        try:
            await db.db.execute("SELECT 1")
        except Exception as e:
            errors.append(f"Database connection failed: {e}")
            
        # 3. Required Directories
        required_dirs = ["core", "infrastructure", "security", "community", "support", "content", "operations", "production"]
        for d in required_dirs:
            if not os.path.isdir(d):
                errors.append(f"Required directory missing: {d}")
                
        if errors:
            for e in errors:
                log.error(f"Startup Validation Error: {e}")
            await db.save_report("startup_failed", {"errors": errors})
            log.critical("Startup validation failed. Raising exception.")
            raise RuntimeError(f"Startup validation failed: {'; '.join(errors)}")
            
        await db.save_report("startup_success", {"status": "all checks passed"})
        log.info("Startup validation passed successfully.")

