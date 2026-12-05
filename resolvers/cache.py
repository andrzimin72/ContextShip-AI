import os
import json
import time
import logging
import hashlib
from typing import Any, Dict, Optional
from functools import lru_cache

logger = logging.getLogger()

# ==========================================
# CONFIG
# ==========================================
CACHE_PROVIDER = os.environ.get("CACHE_PROVIDER", "memory")
# Options: "memory", "redis", "upstash"

# Cache TTLs (in seconds)
CACHE_TTL_EMBEDDINGS = int(os.environ.get("CACHE_TTL_EMBEDDINGS", str(7 * 24 * 3600)))  # 7 days
CACHE_TTL_SEARCH = int(os.environ.get("CACHE_TTL_SEARCH", str(1 * 3600)))  # 1 hour
CACHE_TTL_GRAPH = int(os.environ.get("CACHE_TTL_GRAPH", str(15 * 60)))  # 15 minutes
CACHE_TTL_VISION = int(os.environ.get("CACHE_TTL_VISION", str(24 * 3600)))  # 24 hours

# Upstash Redis config (serverless Redis)
UPSTASH_REDIS_REST_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "")
UPSTASH_REDIS_REST_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")


# ==========================================
# ABSTRACT CACHE INTERFACE
# ==========================================
class CacheBackend:
    """Base cache interface."""
    
    def get(self, key: str) -> Optional[Any]:
        raise NotImplementedError
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        raise NotImplementedError
    
    def delete(self, key: str) -> bool:
        raise NotImplementedError
    
    def exists(self, key: str) -> bool:
        raise NotImplementedError


# ==========================================
# IN-MEMORY CACHE (LRU + TTL)
# ==========================================
class MemoryCache(CacheBackend):
    """
    In-memory cache with TTL support.
    Uses a simple dict with expiration tracking.
    """
    
    def __init__(self, max_size: int = 10000):
        self._cache: Dict[str, Dict] = {}
        self.max_size = max_size
    
    def get(self, key: str) -> Optional[Any]:
        entry = self._cache.get(key)
        if not entry:
            return None
        
        # Check TTL
        if entry["expires_at"] and time.time() > entry["expires_at"]:
            del self._cache[key]
            return None
        
        return entry["value"]
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        # Evict oldest if at capacity
        if len(self._cache) >= self.max_size:
            oldest_key = next(iter(self._cache))
            del self._cache[oldest_key]
        
        expires_at = time.time() + ttl if ttl else None
        self._cache[key] = {
            "value": value,
            "expires_at": expires_at,
            "created_at": time.time()
        }
        return True
    
    def delete(self, key: str) -> bool:
        if key in self._cache:
            del self._cache[key]
            return True
        return False
    
    def exists(self, key: str) -> bool:
        return self.get(key) is not None
    
    def stats(self) -> Dict[str, Any]:
        return {
            "size": len(self._cache),
            "max_size": self.max_size
        }


# ==========================================
# UPSTASH REDIS CACHE (Production-ready)
# ==========================================
class UpstashRedisCache(CacheBackend):
    """
    Serverless Redis cache using Upstash.
    Perfect for Atlassian Forge (no persistent connections needed).
    Requires: pip install upstash-redis
    """
    
    def __init__(self):
        try:
            from upstash_redis import Redis
        except ImportError:
            raise ImportError(
                "Upstash Redis not installed. Run: pip install upstash-redis"
            )
        
        if not UPSTASH_REDIS_REST_URL or not UPSTASH_REDIS_REST_TOKEN:
            raise ValueError(
                "UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN must be set"
            )
        
        self.redis = Redis(url=UPSTASH_REDIS_REST_URL, token=UPSTASH_REDIS_REST_TOKEN)
        logger.info("Connected to Upstash Redis")
    
    def get(self, key: str) -> Optional[Any]:
        value = self.redis.get(key)
        if value is None:
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        serialized = json.dumps(value) if not isinstance(value, str) else value
        if ttl:
            self.redis.set(key, serialized, ex=ttl)
        else:
            self.redis.set(key, serialized)
        return True
    
    def delete(self, key: str) -> bool:
        return self.redis.delete(key) > 0
    
    def exists(self, key: str) -> bool:
        return self.redis.exists(key) > 0


# ==========================================
# CACHE FACTORY
# ==========================================
def get_cache() -> CacheBackend:
    """Returns the appropriate cache backend based on configuration."""
    if CACHE_PROVIDER == "upstash":
        try:
            return UpstashRedisCache()
        except Exception as e:
            logger.warning(f"Failed to initialize Upstash Redis: {e}. Falling back to memory.")
            return MemoryCache()
    elif CACHE_PROVIDER == "memory":
        return MemoryCache()
    else:
        logger.warning(f"Unknown CACHE_PROVIDER: {CACHE_PROVIDER}. Using memory.")
        return MemoryCache()


# ==========================================
# CACHE KEY GENERATORS
# ==========================================
def cache_key_embedding(content_hash: str, model: str) -> str:
    """Generate cache key for embeddings."""
    return f"emb:{model}:{content_hash}"


def cache_key_search(query: str, namespace: str, top_k: int) -> str:
    """Generate cache key for search results."""
    query_hash = hashlib.sha256(query.encode("utf-8")).hexdigest()[:16]
    return f"search:{namespace}:{query_hash}:{top_k}"


def cache_key_graph(issue_key: str) -> str:
    """Generate cache key for graph data."""
    return f"graph:{issue_key}"


def cache_key_vision(asset_id: str, model: str) -> str:
    """Generate cache key for vision analysis."""
    return f"vision:{model}:{asset_id}"


# ==========================================
# DECORATOR FOR EASY CACHING
# ==========================================
def cached(ttl: int, key_func):
    """
    Decorator to cache function results.
    
    Usage:
        @cached(ttl=3600, key_func=lambda args: f"mykey:{args[0]}")
        def my_function(arg1, arg2):
            ...
    """
    def decorator(func):
        cache = get_cache()
        
        def wrapper(*args, **kwargs):
            key = key_func(args, kwargs)
            
            # Try cache first
            cached_value = cache.get(key)
            if cached_value is not None:
                logger.debug(f"Cache HIT: {key}")
                return cached_value
            
            # Cache miss - compute and store
            logger.debug(f"Cache MISS: {key}")
            result = func(*args, **kwargs)
            cache.set(key, result, ttl=ttl)
            return result
        
        return wrapper
    return decorator