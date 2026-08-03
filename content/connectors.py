"""
Content engine HTTP connector with retry, exponential backoff, and rate-limit handling.
"""
import asyncio
import time
from typing import Any, Dict, Optional
import aiohttp
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

_RETRY_DELAYS = (2, 5, 15)  # Seconds between retries


class ConnectorManager:
    """Manages external HTTP connections with retry, rate-limit, and session reuse."""

    # Per-domain next-allowed request time
    _rate_limits: Dict[str, float] = {}

    _HEADERS = {
        "User-Agent": "VeyraBot/1.0 (Discord Bot; Minecraft Content Engine; +https://veyra.bot)",
        "Accept": "application/rss+xml, application/xml, application/json, text/xml, text/html",
    }

    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None

    async def init_session(self):
        if not self.session or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=20, connect=10)
            self.session = aiohttp.ClientSession(
                headers=self._HEADERS,
                timeout=timeout
            )

    async def close_session(self):
        if self.session and not self.session.closed:
            await self.session.close()

    def _domain(self, url: str) -> str:
        try:
            from urllib.parse import urlparse
            return urlparse(url).netloc
        except Exception:
            return url[:50]

    async def _wait_rate_limit(self, domain: str):
        wait_until = self._rate_limits.get(domain, 0)
        remaining = wait_until - time.time()
        if remaining > 0:
            await asyncio.sleep(remaining)

    def _set_rate_limit(self, domain: str, retry_after: float):
        self._rate_limits[domain] = time.time() + retry_after

    async def get_text(self, url: str, ttl: int = 600) -> str:
        """Fetches URL as text with retry and backoff. Raises on persistent failure."""
        await self.init_session()
        domain = self._domain(url)
        await self._wait_rate_limit(domain)

        last_error: Exception = RuntimeError("No attempts made")
        for attempt, delay in enumerate((*_RETRY_DELAYS, None), 0):
            try:
                async with self.session.get(url) as resp:
                    if resp.status == 429:
                        retry_after = float(resp.headers.get("Retry-After", "60"))
                        self._set_rate_limit(domain, retry_after)
                        if delay is not None:
                            await asyncio.sleep(retry_after)
                            continue
                        raise aiohttp.ClientResponseError(
                            resp.request_info, resp.history, status=429
                        )
                    if resp.status == 200:
                        return await resp.text()
                    resp.raise_for_status()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                last_error = e
                if delay is not None:
                    log.debug(f"Fetch retry {attempt + 1} for {url}: {e}")
                    await asyncio.sleep(delay)
        raise last_error

    async def get_json(self, url: str, ttl: int = 300) -> Any:
        """Fetches URL as parsed JSON with retry and backoff."""
        await self.init_session()
        domain = self._domain(url)
        await self._wait_rate_limit(domain)

        last_error: Exception = RuntimeError("No attempts made")
        for attempt, delay in enumerate((*_RETRY_DELAYS, None), 0):
            try:
                async with self.session.get(url) as resp:
                    if resp.status == 429:
                        retry_after = float(resp.headers.get("Retry-After", "60"))
                        self._set_rate_limit(domain, retry_after)
                        if delay is not None:
                            await asyncio.sleep(retry_after)
                            continue
                    if resp.status == 403 or resp.status == 404:
                        raise aiohttp.ClientResponseError(
                            resp.request_info, resp.history, status=resp.status
                        )
                    if resp.status == 200:
                        return await resp.json(content_type=None)
                    resp.raise_for_status()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                last_error = e
                if delay is not None:
                    log.debug(f"JSON fetch retry {attempt + 1} for {url}: {e}")
                    await asyncio.sleep(delay)
        raise last_error

    # ── Convenience wrappers ───────────────────────────────────────────────────

    async def fetch_rss(self, url: str) -> str:
        return await self.get_text(url)

    async def fetch_json(self, url: str) -> Any:
        return await self.get_json(url)

    async def fetch_reddit(self, subreddit: str, mode: str = "hot") -> Any:
        url = f"https://www.reddit.com/r/{subreddit}/{mode}.json?limit=10&t=day"
        return await self.get_json(url)

    async def fetch_github_releases(self, owner: str, repo: str) -> Any:
        url = f"https://api.github.com/repos/{owner}/{repo}/releases?per_page=5"
        return await self.get_json(url)

    async def fetch_github_commits(self, owner: str, repo: str) -> Any:
        url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=5"
        return await self.get_json(url)

    async def fetch_mc_status(self, host: str, port: int = 25565) -> Any:
        url = f"https://api.mcsrvstat.us/3/{host}:{port}"
        return await self.get_json(url)

    async def fetch_youtube_rss(self, yt_channel_id: str) -> str:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={yt_channel_id}"
        return await self.get_text(url)
