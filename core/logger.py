import logging
import sys

class LoggerSystem:
    """Structured logging system with categorized loggers."""
    CATEGORIES = [
        "System", "Startup", "Security", "Automation", 
        "Minecraft", "Tickets", "Analytics", "Errors", "Performance"
    ]

    @staticmethod
    def setup(level_str: str):
        level = getattr(logging, level_str.upper(), logging.INFO)
        formatter = logging.Formatter('[{asctime}] [{levelname:<8}] {name}: {message}', "%Y-%m-%d %H:%M:%S", style='{')
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(formatter)
        
        # Root logger for Veyra
        root_logger = logging.getLogger("veyra")
        root_logger.setLevel(level)
        if not root_logger.handlers:
            root_logger.addHandler(handler)
            root_logger.propagate = False

        # Initialize categories
        for cat in LoggerSystem.CATEGORIES:
            cat_logger = logging.getLogger(f"veyra.{cat.lower()}")
            cat_logger.setLevel(level)
            if not cat_logger.handlers:
                cat_logger.addHandler(handler)
                cat_logger.propagate = False
                
    @staticmethod
    def get_logger(name: str) -> logging.Logger:
        """Retrieve a categorized logger."""
        return logging.getLogger(f"veyra.{name.lower()}")
