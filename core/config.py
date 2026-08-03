import os
from dotenv import load_dotenv

class ConfigManager:
    """Centralized configuration manager with strict validation."""
    def __init__(self):
        load_dotenv()
        # Mandatory
        self.discord_token = self._get_env("DISCORD_TOKEN", required=True)
        
        # Optional with defaults
        self.database_name = self._get_env("DATABASE_NAME", default="veyra.sqlite")
        self.environment = self._get_env("ENVIRONMENT", default="production")
        self.debug_mode = self._get_env("DEBUG_MODE", default="false").lower() == "true"
        self.logging_level = self._get_env("LOGGING_LEVEL", default="INFO")
        self.timezone = self._get_env("TIMEZONE", default="UTC")
        self.bot_status = self._get_env("BOT_STATUS", default="Managing Veyra Communities")
        
        # Hardcoded versioning
        self.version = "1.0.0"
        self.build_number = "100"

    def _get_env(self, key: str, default: str = None, required: bool = False) -> str:
        value = os.getenv(key)
        if required and not value:
            raise EnvironmentError(
                f"Mandatory environment variable '{key}' is not set. "
                "Check your .env file or Replit Secrets panel."
            )
        return value or default
