"""
Minecraft Server Status Monitor — polls servers via mcsrvstat.us API.
"""
from dataclasses import dataclass, field
from typing import Optional
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")


@dataclass
class ServerStatus:
    host: str
    port: int
    online: bool
    players_online: int = 0
    players_max: int = 0
    version: str = ""
    motd: str = ""
    favicon_url: str = ""
    ping_ms: int = 0
    software: str = ""


class MinecraftServerEngine:
    """Parses mcsrvstat.us v3 API responses into ServerStatus objects."""

    @staticmethod
    def parse(data: dict, host: str, port: int) -> ServerStatus:
        if not isinstance(data, dict):
            return ServerStatus(host=host, port=port, online=False)

        online = bool(data.get("online", False))
        if not online:
            return ServerStatus(host=host, port=port, online=False)

        players = data.get("players", {})
        players_online = int(players.get("online", 0))
        players_max    = int(players.get("max", 0))

        version = ""
        ver_data = data.get("version")
        if isinstance(ver_data, str):
            version = ver_data[:60]

        # MOTD — clean colors and formatting codes
        motd = ""
        motd_data = data.get("motd", {})
        if isinstance(motd_data, dict):
            raw_lines = motd_data.get("clean", []) or motd_data.get("raw", [])
            motd = " ".join(raw_lines[:2])[:200]
        elif isinstance(motd_data, str):
            import re
            motd = re.sub(r'§.', '', motd_data)[:200]

        software = data.get("software", "")[:30]
        favicon  = data.get("icon", "")  # base64 — not usable as embed image
        ping     = int(data.get("debug", {}).get("ping", 0))

        return ServerStatus(
            host=host,
            port=port,
            online=True,
            players_online=players_online,
            players_max=players_max,
            version=version,
            motd=motd,
            favicon_url="",  # base64 not embeddable directly
            ping_ms=ping,
            software=software,
        )
