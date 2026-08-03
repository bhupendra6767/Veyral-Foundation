import json
import io
import datetime
from typing import Any
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("release")


class ConfigurationExporter:
    """Exports guild backup data to portable JSON format with metadata."""

    @staticmethod
    def to_json(backup_data: dict, pretty: bool = True) -> str:
        """Serializes a backup dict to a JSON string."""
        return json.dumps(backup_data, indent=2 if pretty else None, default=str, ensure_ascii=False)

    @staticmethod
    def to_bytes(backup_data: dict) -> bytes:
        """Serializes a backup dict to UTF-8 encoded JSON bytes (for Discord file upload)."""
        return ConfigurationExporter.to_json(backup_data).encode("utf-8")

    @staticmethod
    def to_file_object(backup_data: dict, guild_name: str = "guild") -> io.BytesIO:
        """Returns a BytesIO file object suitable for discord.File()."""
        content = ConfigurationExporter.to_bytes(backup_data)
        buf = io.BytesIO(content)
        buf.seek(0)
        return buf

    @staticmethod
    def filename(guild_id: int) -> str:
        """Generates a timestamped filename for the backup file."""
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        return f"veyra_backup_{guild_id}_{ts}.json"

    @staticmethod
    def validate_size(backup_data: dict, max_mb: float = 8.0) -> tuple[bool, str]:
        """Returns (ok, message). Warns if backup exceeds Discord's file limit."""
        size_bytes = len(ConfigurationExporter.to_bytes(backup_data))
        size_mb = size_bytes / (1024 * 1024)
        if size_mb > max_mb:
            return False, f"Backup is too large to upload ({size_mb:.2f} MB > {max_mb} MB limit)."
        return True, f"Backup size: {size_mb:.2f} MB"
