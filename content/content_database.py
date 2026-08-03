import time
import hashlib
from typing import List, Dict, Any, Optional
from core.database import DatabaseManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")


class ContentDatabase:
    """Manages the database for the Minecraft Content Intelligence Engine."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    async def init_schema(self):
        """Initializes all tables required by the content engine."""

        # ── Core sources ───────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_content_sources (
                source_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                name TEXT,
                type TEXT,
                url TEXT,
                enabled INTEGER DEFAULT 1,
                last_fetched REAL DEFAULT 0,
                health TEXT DEFAULT 'good',
                error_count INTEGER DEFAULT 0
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_published_content (
                content_id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER DEFAULT 0,
                guild_id INTEGER,
                hash TEXT,
                title TEXT,
                url TEXT,
                category TEXT,
                published_at REAL,
                message_id INTEGER DEFAULT 0,
                channel_id INTEGER DEFAULT 0
            )
        ''')
        # Per-guild dedup index — hash only needs to be unique per guild
        await self.db.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS idx_published_guild_hash
            ON veyra_published_content(guild_id, hash)
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_content_routing (
                guild_id INTEGER,
                category TEXT,
                channel_id INTEGER,
                PRIMARY KEY (guild_id, category)
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_content_stats (
                guild_id INTEGER,
                category TEXT,
                published_count INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, category)
            )
        ''')

        # ── YouTube channels ───────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_youtube_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                yt_channel_id TEXT,
                channel_name TEXT,
                last_video_id TEXT DEFAULT '',
                enabled INTEGER DEFAULT 1,
                route_channel_id INTEGER DEFAULT 0
            )
        ''')
        await self.db.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS idx_yt_guild_channel
            ON veyra_youtube_channels(guild_id, yt_channel_id)
        ''')

        # ── Reddit feeds ───────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_reddit_feeds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                subreddit TEXT,
                mode TEXT DEFAULT 'hot',
                last_post_id TEXT DEFAULT '',
                enabled INTEGER DEFAULT 1,
                route_channel_id INTEGER DEFAULT 0
            )
        ''')
        await self.db.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS idx_reddit_guild_sub
            ON veyra_reddit_feeds(guild_id, subreddit)
        ''')

        # ── GitHub repos ───────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_github_repos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                owner TEXT,
                repo TEXT,
                track_releases INTEGER DEFAULT 1,
                track_commits INTEGER DEFAULT 0,
                last_release_id TEXT DEFAULT '',
                last_commit_sha TEXT DEFAULT '',
                enabled INTEGER DEFAULT 1,
                route_channel_id INTEGER DEFAULT 0
            )
        ''')
        await self.db.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS idx_github_guild_repo
            ON veyra_github_repos(guild_id, owner, repo)
        ''')

        # ── Minecraft servers ──────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_mc_servers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                name TEXT,
                host TEXT,
                port INTEGER DEFAULT 25565,
                enabled INTEGER DEFAULT 1,
                last_online INTEGER DEFAULT 1,
                last_players INTEGER DEFAULT 0,
                last_version TEXT DEFAULT '',
                last_motd TEXT DEFAULT '',
                alert_channel_id INTEGER DEFAULT 0
            )
        ''')

        # ── Fetch cache ────────────────────────────────────────────────────────
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS veyra_fetch_cache (
                url_hash TEXT PRIMARY KEY,
                data TEXT,
                expires_at REAL
            )
        ''')

        await self.db.commit()
        log.info("Content Intelligence schema initialized.")

    # ── Core source methods ────────────────────────────────────────────────────

    async def add_source(self, guild_id: int, name: str, source_type: str, url: str) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_content_sources (guild_id, name, type, url) VALUES (?, ?, ?, ?)",
            (guild_id, name, source_type, url)
        )
        await self.db.commit()
        return cursor.lastrowid

    async def get_sources(self, guild_id: int = None, source_type: str = None) -> List[tuple]:
        if guild_id and source_type:
            return await self.db.fetchall(
                "SELECT * FROM veyra_content_sources WHERE guild_id=? AND type=? AND enabled=1",
                (guild_id, source_type)
            )
        if guild_id:
            return await self.db.fetchall(
                "SELECT * FROM veyra_content_sources WHERE guild_id=? AND enabled=1", (guild_id,)
            )
        return await self.db.fetchall("SELECT * FROM veyra_content_sources WHERE enabled=1")

    async def remove_source(self, guild_id: int, source_id: int) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_content_sources WHERE guild_id=? AND source_id=?",
            (guild_id, source_id)
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def is_duplicate(self, guild_id: int, content_hash: str) -> bool:
        row = await self.db.fetchone(
            "SELECT 1 FROM veyra_published_content WHERE guild_id=? AND hash=?",
            (guild_id, content_hash)
        )
        return bool(row)

    async def log_published(self, source_id: int, guild_id: int, content_hash: str,
                            title: str, url: str, category: str,
                            message_id: int = 0, channel_id: int = 0):
        try:
            await self.db.execute(
                "INSERT INTO veyra_published_content "
                "(source_id, guild_id, hash, title, url, category, published_at, message_id, channel_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (source_id, guild_id, content_hash, title, url, category, time.time(), message_id, channel_id)
            )
            await self.db.execute(
                "INSERT INTO veyra_content_stats (guild_id, category, published_count) VALUES (?, ?, 1) "
                "ON CONFLICT(guild_id, category) DO UPDATE SET published_count = published_count + 1",
                (guild_id, category)
            )
            await self.db.commit()
        except Exception:
            pass  # Duplicate insert — silently skip

    async def get_route(self, guild_id: int, category: str) -> Optional[int]:
        row = await self.db.fetchone(
            "SELECT channel_id FROM veyra_content_routing WHERE guild_id=? AND category=?",
            (guild_id, category)
        )
        if row:
            return row[0]
        row = await self.db.fetchone(
            "SELECT channel_id FROM veyra_content_routing WHERE guild_id=? AND category='All'",
            (guild_id,)
        )
        return row[0] if row else None

    async def set_route(self, guild_id: int, category: str, channel_id: int):
        await self.db.execute(
            "DELETE FROM veyra_content_routing WHERE guild_id=? AND category=?",
            (guild_id, category)
        )
        await self.db.execute(
            "INSERT INTO veyra_content_routing (guild_id, category, channel_id) VALUES (?, ?, ?)",
            (guild_id, category, channel_id)
        )
        await self.db.commit()

    async def get_all_routes(self, guild_id: int) -> List[tuple]:
        return await self.db.fetchall(
            "SELECT category, channel_id FROM veyra_content_routing WHERE guild_id=?", (guild_id,)
        )

    async def update_source_health(self, source_id: int, health: str, error_increment: int = 0):
        await self.db.execute(
            "UPDATE veyra_content_sources SET health=?, error_count=error_count+?, last_fetched=? "
            "WHERE source_id=?",
            (health, error_increment, time.time(), source_id)
        )
        await self.db.commit()

    def generate_hash(self, *parts: str) -> str:
        key = "".join(str(p) for p in parts)
        return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]

    # ── YouTube ────────────────────────────────────────────────────────────────

    async def add_youtube(self, guild_id: int, yt_channel_id: str,
                          channel_name: str, route_channel_id: int) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_youtube_channels (guild_id, yt_channel_id, channel_name, route_channel_id) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(guild_id, yt_channel_id) DO UPDATE SET "
            "channel_name=excluded.channel_name, route_channel_id=excluded.route_channel_id, enabled=1",
            (guild_id, yt_channel_id, channel_name, route_channel_id)
        )
        await self.db.commit()
        return cursor.lastrowid

    async def remove_youtube(self, guild_id: int, yt_channel_id: str) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_youtube_channels WHERE guild_id=? AND yt_channel_id=?",
            (guild_id, yt_channel_id)
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def get_youtube_channels(self, guild_id: int = None) -> List[tuple]:
        if guild_id:
            return await self.db.fetchall(
                "SELECT id, yt_channel_id, channel_name, last_video_id, route_channel_id "
                "FROM veyra_youtube_channels WHERE guild_id=? AND enabled=1", (guild_id,)
            )
        return await self.db.fetchall(
            "SELECT id, guild_id, yt_channel_id, channel_name, last_video_id, route_channel_id "
            "FROM veyra_youtube_channels WHERE enabled=1"
        )

    async def update_youtube_last(self, row_id: int, last_video_id: str):
        await self.db.execute(
            "UPDATE veyra_youtube_channels SET last_video_id=? WHERE id=?",
            (last_video_id, row_id)
        )
        await self.db.commit()

    # ── Reddit ─────────────────────────────────────────────────────────────────

    async def add_reddit(self, guild_id: int, subreddit: str, mode: str, route_channel_id: int) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_reddit_feeds (guild_id, subreddit, mode, route_channel_id) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(guild_id, subreddit) DO UPDATE SET "
            "mode=excluded.mode, route_channel_id=excluded.route_channel_id, enabled=1",
            (guild_id, subreddit.lower(), mode, route_channel_id)
        )
        await self.db.commit()
        return cursor.lastrowid

    async def remove_reddit(self, guild_id: int, subreddit: str) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_reddit_feeds WHERE guild_id=? AND subreddit=?",
            (guild_id, subreddit.lower())
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def get_reddit_feeds(self, guild_id: int = None) -> List[tuple]:
        if guild_id:
            return await self.db.fetchall(
                "SELECT id, subreddit, mode, last_post_id, route_channel_id "
                "FROM veyra_reddit_feeds WHERE guild_id=? AND enabled=1", (guild_id,)
            )
        return await self.db.fetchall(
            "SELECT id, guild_id, subreddit, mode, last_post_id, route_channel_id "
            "FROM veyra_reddit_feeds WHERE enabled=1"
        )

    async def update_reddit_last(self, row_id: int, last_post_id: str):
        await self.db.execute(
            "UPDATE veyra_reddit_feeds SET last_post_id=? WHERE id=?", (last_post_id, row_id)
        )
        await self.db.commit()

    # ── GitHub ─────────────────────────────────────────────────────────────────

    async def add_github(self, guild_id: int, owner: str, repo: str,
                         track_releases: bool, track_commits: bool,
                         route_channel_id: int) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_github_repos "
            "(guild_id, owner, repo, track_releases, track_commits, route_channel_id) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(guild_id, owner, repo) DO UPDATE SET "
            "track_releases=excluded.track_releases, track_commits=excluded.track_commits, "
            "route_channel_id=excluded.route_channel_id, enabled=1",
            (guild_id, owner.lower(), repo.lower(), int(track_releases), int(track_commits), route_channel_id)
        )
        await self.db.commit()
        return cursor.lastrowid

    async def remove_github(self, guild_id: int, owner: str, repo: str) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_github_repos WHERE guild_id=? AND owner=? AND repo=?",
            (guild_id, owner.lower(), repo.lower())
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def get_github_repos(self, guild_id: int = None) -> List[tuple]:
        if guild_id:
            return await self.db.fetchall(
                "SELECT id, owner, repo, track_releases, track_commits, last_release_id, last_commit_sha, route_channel_id "
                "FROM veyra_github_repos WHERE guild_id=? AND enabled=1", (guild_id,)
            )
        return await self.db.fetchall(
            "SELECT id, guild_id, owner, repo, track_releases, track_commits, last_release_id, last_commit_sha, route_channel_id "
            "FROM veyra_github_repos WHERE enabled=1"
        )

    async def update_github_last(self, row_id: int, last_release_id: str = None, last_commit_sha: str = None):
        if last_release_id is not None:
            await self.db.execute(
                "UPDATE veyra_github_repos SET last_release_id=? WHERE id=?", (last_release_id, row_id)
            )
        if last_commit_sha is not None:
            await self.db.execute(
                "UPDATE veyra_github_repos SET last_commit_sha=? WHERE id=?", (last_commit_sha, row_id)
            )
        await self.db.commit()

    # ── Minecraft servers ──────────────────────────────────────────────────────

    async def add_mc_server(self, guild_id: int, name: str, host: str,
                            port: int, alert_channel_id: int) -> int:
        cursor = await self.db.execute(
            "INSERT INTO veyra_mc_servers (guild_id, name, host, port, alert_channel_id) "
            "VALUES (?, ?, ?, ?, ?)",
            (guild_id, name, host, port, alert_channel_id)
        )
        await self.db.commit()
        return cursor.lastrowid

    async def remove_mc_server(self, guild_id: int, name: str) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM veyra_mc_servers WHERE guild_id=? AND name=?", (guild_id, name)
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def get_mc_servers(self, guild_id: int = None) -> List[tuple]:
        if guild_id:
            return await self.db.fetchall(
                "SELECT id, name, host, port, last_online, last_players, last_version, last_motd, alert_channel_id "
                "FROM veyra_mc_servers WHERE guild_id=? AND enabled=1", (guild_id,)
            )
        return await self.db.fetchall(
            "SELECT id, guild_id, name, host, port, last_online, last_players, last_version, last_motd, alert_channel_id "
            "FROM veyra_mc_servers WHERE enabled=1"
        )

    async def update_mc_server_status(self, server_id: int, online: bool,
                                       players: int, version: str, motd: str):
        await self.db.execute(
            "UPDATE veyra_mc_servers SET last_online=?, last_players=?, last_version=?, last_motd=? WHERE id=?",
            (int(online), players, version, motd, server_id)
        )
        await self.db.commit()

    # ── Fetch cache ────────────────────────────────────────────────────────────

    async def get_cache(self, url: str) -> Optional[str]:
        url_hash = self.generate_hash(url)
        row = await self.db.fetchone(
            "SELECT data FROM veyra_fetch_cache WHERE url_hash=? AND expires_at > ?",
            (url_hash, time.time())
        )
        return row[0] if row else None

    async def set_cache(self, url: str, data: str, ttl_seconds: int = 600):
        url_hash = self.generate_hash(url)
        await self.db.execute(
            "INSERT INTO veyra_fetch_cache (url_hash, data, expires_at) VALUES (?, ?, ?) "
            "ON CONFLICT(url_hash) DO UPDATE SET data=excluded.data, expires_at=excluded.expires_at",
            (url_hash, data, time.time() + ttl_seconds)
        )
        await self.db.commit()

    async def clean_cache(self):
        await self.db.execute("DELETE FROM veyra_fetch_cache WHERE expires_at < ?", (time.time(),))
        await self.db.commit()
