import json
from typing import Union
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("release")


class ConfigurationImporter:
    """Parses and validates backup data from JSON strings or file bytes."""

    @staticmethod
    def from_json(raw: str) -> dict:
        """Parses a JSON string into a backup dict. Raises ValueError on malformed input."""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON: {e}")
        if not isinstance(data, dict):
            raise ValueError("Backup must be a JSON object at the top level.")
        return data

    @staticmethod
    def from_bytes(raw: bytes, encoding: str = "utf-8") -> dict:
        """Parses raw bytes into a backup dict."""
        try:
            return ConfigurationImporter.from_json(raw.decode(encoding))
        except UnicodeDecodeError as e:
            raise ValueError(f"Could not decode backup file: {e}")

    @staticmethod
    def quick_summary(backup_data: dict) -> str:
        """Returns a one-line human-readable summary of the backup contents."""
        import datetime
        guild_id = backup_data.get("guild_id", "?")
        ts = backup_data.get("timestamp")
        version = backup_data.get("version", "?")
        modules = list(backup_data.get("modules", {}).keys())

        if ts:
            dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc)
            time_str = dt.strftime("%Y-%m-%d %H:%M UTC")
        else:
            time_str = "unknown time"

        return (
            f"Backup v{version} — Guild {guild_id} — {time_str} — "
            f"Modules: {', '.join(modules) if modules else 'none'}"
        )
