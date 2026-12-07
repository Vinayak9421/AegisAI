"""Unified CachePort with optional Redis backend, bounded TTL memory fallback, and event-driven invalidation."""

from collections import OrderedDict
import json
import threading
import time
from typing import Any, Dict, Optional
import uuid

try:
    from cachetools import TTLCache
except ImportError:  # Pure-stdlib bounded LRU+TTL fallback when cachetools is absent
    class TTLCache:  # type: ignore[no-redef]
        def __init__(self, maxsize: int = 2048, ttl: int = 300):
            self.maxsize = max(1, maxsize)
            self.ttl = ttl
            self._data: OrderedDict[str, tuple[Any, float]] = OrderedDict()

        def __contains__(self, key: object) -> bool:
            item = self._data.get(key)  # type: ignore[arg-type]
            if item is None:
                return False
            if time.monotonic() > item[1]:
                self._data.pop(key, None)  # type: ignore[arg-type]
                return False
            return True

        def __getitem__(self, key: str) -> Any:
            val, exp = self._data[key]
            if time.monotonic() > exp:
                self._data.pop(key, None)
                raise KeyError(key)
            self._data.move_to_end(key)
            return val

        def __setitem__(self, key: str, value: Any) -> None:
            self._data[key] = (value, time.monotonic() + self.ttl)
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

        def pop(self, key: str, default: Any = None) -> Any:
            item = self._data.pop(key, None)
            return item[0] if item is not None else default

        def keys(self):
            return list(self._data.keys())

        def clear(self) -> None:
            self._data.clear()

        def __len__(self) -> int:
            return len(self._data)

from app.core.config import settings
from app.core.logging import logger


class CacheManager:
    """
    Thread-safe cache-aside manager supporting Redis (when REDIS_URL is reachable)
    with automatic fallback to a bounded in-memory TTL store.
    Never caches plaintext credentials or secrets.
    """

    def __init__(self, maxsize: int = 2048, default_ttl: int = 300):
        self._lock = threading.RLock()
        self._default_ttl = default_ttl
        self._memory: TTLCache = TTLCache(maxsize=maxsize, ttl=default_ttl)
        self._expiries: Dict[str, float] = {}
        self._redis = None
        self._backend = "memory_ttl"
        self._hits = 0
        self._misses = 0
        self._writes = 0
        self._invalidations = 0
        self._init_redis()

    def _init_redis(self) -> None:
        if not settings.REDIS_URL:
            return
        try:
            import redis

            client = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=2)
            client.ping()
            self._redis = client
            self._backend = "redis"
            logger.info("CacheManager connected to Redis backend.")
        except Exception as e:
            logger.warning(f"Redis unreachable ({e}); CacheManager using in-process TTLCache fallback.")
            self._redis = None
            self._backend = "memory_ttl"

    @property
    def backend_name(self) -> str:
        return self._backend

    def get(self, key: str) -> Optional[Any]:
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                if raw is None:
                    with self._lock:
                        self._misses += 1
                    return None
                with self._lock:
                    self._hits += 1
                return json.loads(raw)
            except Exception as e:
                logger.warning(f"Redis get failed for '{key}': {e}")

        with self._lock:
            exp = self._expiries.get(key)
            if exp is not None and time.monotonic() > exp:
                self._memory.pop(key, None)
                self._expiries.pop(key, None)
                self._misses += 1
                return None
            if key in self._memory:
                self._hits += 1
                return self._memory[key]
            self._misses += 1
            return None

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        ttl = max(1, int(ttl_seconds or self._default_ttl))
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl, json.dumps(value, default=str))
                with self._lock:
                    self._writes += 1
                return
            except Exception as e:
                logger.warning(f"Redis set failed for '{key}': {e}")

        with self._lock:
            self._memory[key] = value
            self._expiries[key] = time.monotonic() + ttl
            self._writes += 1

    def delete(self, *keys: str) -> int:
        deleted = 0
        if not keys:
            return 0
        if self._redis is not None:
            try:
                deleted += int(self._redis.delete(*keys))
            except Exception as e:
                logger.warning(f"Redis delete failed: {e}")

        with self._lock:
            for k in keys:
                if k in self._memory:
                    self._memory.pop(k, None)
                    deleted += 1
                self._expiries.pop(k, None)
            self._invalidations += deleted
        return deleted

    def delete_prefix(self, prefix: str) -> int:
        deleted = 0
        if self._redis is not None:
            try:
                cursor = 0
                while True:
                    cursor, batch = self._redis.scan(cursor=cursor, match=f"{prefix}*", count=200)
                    if batch:
                        deleted += int(self._redis.delete(*batch))
                    if cursor == 0:
                        break
            except Exception as e:
                logger.warning(f"Redis delete_prefix failed for '{prefix}': {e}")

        with self._lock:
            matching = [k for k in list(self._memory.keys()) if str(k).startswith(prefix)]
            for k in matching:
                self._memory.pop(k, None)
                self._expiries.pop(k, None)
            deleted += len(matching)
            self._invalidations += len(matching)
        return deleted

    def clear(self) -> None:
        if self._redis is not None:
            try:
                self.delete_prefix("")
            except Exception:
                pass
        with self._lock:
            self._memory.clear()
            self._expiries.clear()
            self._hits = 0
            self._misses = 0
            self._writes = 0
            self._invalidations = 0

    # ------------------------------------------------------------------
    # Domain-Specific Invalidators & Security Revocation Helpers
    # ------------------------------------------------------------------

    def invalidate_benchmarks(self) -> None:
        self.delete_prefix("bench:")

    def invalidate_admin(self) -> None:
        self.delete_prefix("admin:")

    def invalidate_tenant_targets(self, tenant_id: Optional[uuid.UUID]) -> None:
        if tenant_id:
            self.delete_prefix(f"tenant:{tenant_id}:targets:")
        self.invalidate_admin()

    def invalidate_tenant_jobs(self, tenant_id: Optional[uuid.UUID], job_id: Optional[uuid.UUID] = None) -> None:
        if tenant_id:
            self.delete_prefix(f"tenant:{tenant_id}:jobs:")
            self.delete_prefix(f"tenant:{tenant_id}:certs:")
        if job_id:
            self.delete(f"cert:job:{job_id}")
            self.delete_prefix("bench:taxonomy_graph:")
        self.invalidate_admin()

    def revoke_jwt_jti(self, jti: str, ttl_seconds: int = 3600) -> None:
        if jti:
            self.set(f"auth:revoked:{jti}", True, ttl_seconds=max(1, ttl_seconds))

    def is_jwt_jti_revoked(self, jti: Optional[str]) -> bool:
        if not jti:
            return False
        return bool(self.get(f"auth:revoked:{jti}"))

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total_reqs = self._hits + self._misses
            hit_rate = round((self._hits / total_reqs) * 100.0, 2) if total_reqs > 0 else 0.0
            key_count = len(self._memory)
            if self._redis is not None:
                try:
                    key_count = int(self._redis.dbsize())
                except Exception:
                    pass
            return {
                "backend": self._backend,
                "hits": self._hits,
                "misses": self._misses,
                "writes": self._writes,
                "invalidations": self._invalidations,
                "hit_rate_pct": hit_rate,
                "cached_keys": key_count,
            }


cache = CacheManager()
