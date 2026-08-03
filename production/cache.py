import time
from collections import OrderedDict
from typing import Any, Optional

class LRUCache:
    """Lightweight LRU Cache for memory optimization."""
    def __init__(self, capacity: int = 100, ttl_seconds: int = 300):
        self.capacity = capacity
        self.ttl = ttl_seconds
        self.cache = OrderedDict()
        self.timestamps = {}
        
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[Any]:
        if key not in self.cache:
            self.misses += 1
            return None
            
        if time.time() - self.timestamps[key] > self.ttl:
            self.misses += 1
            self._remove(key)
            return None
            
        self.hits += 1
        # Move to end to show it was recently used
        self.cache.move_to_end(key)
        return self.cache[key]

    def set(self, key: str, value: Any):
        if key in self.cache:
            self.cache.move_to_end(key)
        self.cache[key] = value
        self.timestamps[key] = time.time()
        if len(self.cache) > self.capacity:
            self._remove_oldest()

    def _remove(self, key: str):
        if key in self.cache:
            del self.cache[key]
            del self.timestamps[key]

    def _remove_oldest(self):
        key, _ = self.cache.popitem(last=False)
        if key in self.timestamps:
            del self.timestamps[key]

    def clear(self):
        self.cache.clear()
        self.timestamps.clear()

    def get_stats(self) -> dict:
        total = self.hits + self.misses
        hit_ratio = round((self.hits / total * 100) if total > 0 else 0, 2)
        return {
            "size": len(self.cache),
            "capacity": self.capacity,
            "hits": self.hits,
            "misses": self.misses,
            "hit_ratio": hit_ratio
        }

class CacheManager:
    """Centralized manager for various cache domains."""
    def __init__(self):
        self.guild_settings = LRUCache(capacity=50, ttl_seconds=600)
        self.roles = LRUCache(capacity=200, ttl_seconds=300)
        self.channels = LRUCache(capacity=200, ttl_seconds=300)
        self.misc = LRUCache(capacity=100, ttl_seconds=120)

global_cache = CacheManager()
