import aiohttp
import asyncio
import time
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("production")

class APIClient:
    """Reusable async API wrapper optimized for production environments."""
    
    def __init__(self):
        self.session: aiohttp.ClientSession | None = None
        
    async def init(self):
        if not self.session:
            # Setup connection pooling and timeouts
            timeout = aiohttp.ClientTimeout(total=15)
            connector = aiohttp.TCPConnector(limit=100, keepalive_timeout=30)
            self.session = aiohttp.ClientSession(connector=connector, timeout=timeout)
            
    async def close(self):
        if self.session:
            await self.session.close()

    async def fetch(self, url: str, method: str = "GET", retries: int = 3, **kwargs) -> tuple[int, any]:
        """Fetches data with exponential backoff and rate limit handling."""
        await self.init()
        
        attempt = 0
        backoff = 1.0
        
        while attempt < retries:
            try:
                start = time.perf_counter()
                async with self.session.request(method, url, **kwargs) as response:
                    status = response.status
                    if status == 429: # Rate limited
                        retry_after = int(response.headers.get("Retry-After", backoff))
                        log.warning(f"Rate limited on {url}. Retrying in {retry_after}s.")
                        await asyncio.sleep(retry_after)
                        attempt += 1
                        continue
                        
                    if status >= 500: # Server error
                        log.warning(f"Server error {status} on {url}. Retrying in {backoff}s.")
                        await asyncio.sleep(backoff)
                        backoff *= 2
                        attempt += 1
                        continue

                    try:
                        data = await response.json()
                    except:
                        data = await response.text()
                        
                    return status, data
                    
            except asyncio.TimeoutError:
                log.warning(f"Timeout on {url}. Retrying in {backoff}s.")
                await asyncio.sleep(backoff)
                backoff *= 2
                attempt += 1
            except Exception as e:
                log.error(f"HTTP error on {url}: {e}")
                return 0, str(e)
                
        return 0, "Max retries exceeded"

