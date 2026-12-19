"""Redis for sessions, autoscan cache, and simple rate limits.

``REDIS_URL`` пустой → in-memory backend (процесс живёт, тесты без Redis).
Если URL задан, но пакет/сервер недоступны → memory-fallback (не маскируем:
``backend`` / ``redis_available`` честно отражают состояние).
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from typing import Any

from analitik_importa.config import get_settings

_SESSION_PREFIX = "ai:sess:"
_AUTOSCAN_PREFIX = "ai:autoscan:"
_RATELIMIT_PREFIX = "ai:rl:"
_LOCK_PREFIX = "ai:lock:"
_METRIC_PREFIX = "ai:metric:"


class _MemoryBackend:
    """Process-local store with TTL (тесты / dev без Redis)."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}
        self._lock = threading.Lock()

    def setex(self, key: str, ttl_sec: int, value: str) -> None:
        exp = time.time() + max(1, int(ttl_sec))
        with self._lock:
            self._data[key] = (value, exp)

    def set(self, key: str, value: str, *, ex: int | None = None) -> None:
        exp = time.time() + ex if ex else None
        with self._lock:
            self._data[key] = (value, exp)

    def get(self, key: str) -> str | None:
        with self._lock:
            row = self._data.get(key)
            if not row:
                return None
            value, exp = row
            if exp is not None and time.time() >= exp:
                del self._data[key]
                return None
            return value

    def delete(self, *keys: str) -> int:
        n = 0
        with self._lock:
            for k in keys:
                if k in self._data:
                    del self._data[k]
                    n += 1
        return n

    def incr(self, key: str) -> int:
        with self._lock:
            row = self._data.get(key)
            if not row or (row[1] is not None and time.time() >= row[1]):
                self._data[key] = ("1", None)
                return 1
            n = int(row[0]) + 1
            self._data[key] = (str(n), row[1])
            return n

    def expire(self, key: str, ttl_sec: int) -> None:
        with self._lock:
            row = self._data.get(key)
            if not row:
                return
            self._data[key] = (row[0], time.time() + max(1, int(ttl_sec)))

    def set_nx(self, key: str, value: str, *, ttl_sec: int) -> bool:
        now = time.time()
        with self._lock:
            row = self._data.get(key)
            if row:
                _old, exp = row
                if exp is None or now < exp:
                    return False
            self._data[key] = (value, now + max(1, int(ttl_sec)))
            return True

    def ping(self) -> bool:
        return True

    def incrbyfloat(self, key: str, value: float) -> float:
        with self._lock:
            row = self._data.get(key)
            current = 0.0
            exp = None
            if row and (row[1] is None or time.time() < row[1]):
                current = float(row[0])
                exp = row[1]
            nxt = current + float(value)
            self._data[key] = (str(nxt), exp)
            return nxt

    def keys_with_prefix(self, prefix: str) -> list[str]:
        now = time.time()
        with self._lock:
            out: list[str] = []
            for key, (_value, exp) in list(self._data.items()):
                if exp is not None and now >= exp:
                    del self._data[key]
                    continue
                if key.startswith(prefix):
                    out.append(key)
            return out


class RedisStore:
    """Thin façade over redis-py or memory."""

    def __init__(self, url: str | None = None) -> None:
        raw = (url if url is not None else (get_settings().redis_url or "")).strip()
        self.url = raw
        self._memory = _MemoryBackend()
        self._client: Any = None
        self._error: str | None = None
        self._held_locks: dict[str, str] = {}
        self._held_lock = threading.Lock()
        from analitik_importa.http_security import is_production

        if not raw:
            if is_production():
                raise RuntimeError("REDIS_URL обязателен при APP_ENV=prod/stage.")
            return
        try:
            import redis  # type: ignore[import-untyped]
        except ImportError as exc:
            self._error = "пакет redis не установлен (pip install redis)"
            if is_production():
                raise RuntimeError(self._error) from exc
            return
        try:
            client = redis.from_url(raw, decode_responses=True, socket_connect_timeout=1.5)
            client.ping()
            self._client = client
        except Exception as exc:  # noqa: BLE001 — в dev допустим memory-fallback
            self._error = f"Redis недоступен: {exc}"
            self._client = None
            if is_production():
                raise RuntimeError(self._error) from exc

    @property
    def redis_available(self) -> bool:
        return self._client is not None

    @property
    def backend(self) -> str:
        if self._client is not None:
            return "redis"
        if self.url and self._error:
            return "memory-fallback"
        return "memory"

    def _b(self) -> Any:
        return self._client if self._client is not None else self._memory

    # --- sessions (token_hash → user_id) ---

    def put_session(self, token_hash: str, user_id: int, *, ttl_sec: int = 30 * 24 * 3600) -> None:
        self._b().setex(f"{_SESSION_PREFIX}{token_hash}", int(ttl_sec), str(int(user_id)))

    def get_session_user_id(self, token_hash: str) -> int | None:
        raw = self._b().get(f"{_SESSION_PREFIX}{token_hash}")
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    def delete_session(self, token_hash: str) -> None:
        self._b().delete(f"{_SESSION_PREFIX}{token_hash}")

    # --- autoscan / price cache ---

    def get_json(self, key: str) -> Any | None:
        raw = self._b().get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    def set_json(self, key: str, value: Any, *, ttl_sec: int = 86400) -> None:
        payload = json.dumps(value, ensure_ascii=False, default=str)
        self._b().setex(key, int(ttl_sec), payload)

    def autoscan_key(self, day: str, tenant_id: int | None = None) -> str:
        from analitik_importa.tenant import current_tenant_id

        tid = current_tenant_id() if tenant_id is None else int(tenant_id)
        return f"{_AUTOSCAN_PREFIX}{tid}:{day}"

    # --- rate limit ---

    def allow_rate(self, bucket: str, *, limit: int = 60, window_sec: int = 60) -> bool:
        """True если запрос в лимите. INCR + EXPIRE на первом хите."""
        key = f"{_RATELIMIT_PREFIX}{bucket}"
        b = self._b()
        n = int(b.incr(key))
        if n == 1:
            b.expire(key, int(window_sec))
        return n <= int(limit)

    # --- locks (sync / jobs) ---

    def try_lock(self, name: str, *, ttl_sec: int = 180) -> bool:
        key = f"{_LOCK_PREFIX}{name}"
        token = secrets.token_hex(16)
        if self._client is not None:
            acquired = bool(self._client.set(key, token, nx=True, ex=int(ttl_sec)))
        else:
            acquired = self._memory.set_nx(key, token, ttl_sec=ttl_sec)
        if acquired:
            with self._held_lock:
                self._held_locks[key] = token
        return acquired

    def add_metric(self, name: str, value: float = 1.0) -> None:
        self.add_metric_raw(f"{_METRIC_PREFIX}{name}", value)

    def add_metric_raw(self, key: str, value: float) -> None:
        backend = self._b()
        if hasattr(backend, "incrbyfloat"):
            backend.incrbyfloat(key, float(value))
            return
        current = float(backend.get(key) or 0.0)
        backend.set(key, str(current + float(value)))

    def metric_values(self) -> dict[str, float]:
        backend = self._b()
        if self._client is not None:
            keys = list(self._client.scan_iter(match=f"{_METRIC_PREFIX}*", count=100))
        else:
            keys = self._memory.keys_with_prefix(_METRIC_PREFIX)
        out: dict[str, float] = {}
        for key in keys:
            raw = backend.get(key)
            if raw is None:
                continue
            name = str(key)[len(_METRIC_PREFIX) :]
            try:
                out[name] = float(raw)
            except (TypeError, ValueError):
                continue
        return out

    def unlock(self, name: str) -> None:
        key = f"{_LOCK_PREFIX}{name}"
        with self._held_lock:
            token = self._held_locks.pop(key, None)
        if not token:
            return
        if self._client is not None:
            current = self._client.get(key)
            if current == token:
                self._client.delete(key)
            return
        current = self._memory.get(key)
        if current == token:
            self._memory.delete(key)


_store: RedisStore | None = None
_store_lock = threading.Lock()


def get_redis() -> RedisStore:
    """Process singleton (перечитывает Settings при первом вызове)."""
    global _store
    with _store_lock:
        if _store is None:
            _store = RedisStore()
        return _store


def reset_redis_for_tests() -> None:
    """Сброс синглтона между тестами."""
    global _store
    with _store_lock:
        _store = None
