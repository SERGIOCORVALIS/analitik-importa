"""Стартовые проверки плоскости данных."""

from __future__ import annotations

from analitik_importa.db import parse_database_url
from analitik_importa.http_security import is_production
from analitik_importa.observability import log_event
from analitik_importa.redis_store import get_redis


def assert_runtime_ready() -> None:
    """Витрина и кабинет. Prod/stage: живой Redis; PostgreSQL URL допустим."""
    cfg = parse_database_url()
    if is_production() and cfg.dialect != "postgresql":
        raise RuntimeError(
            "APP_ENV=prod/stage требует DATABASE_URL=postgresql://… "
            "SQLite допустим только в dev/test."
        )
    if not is_production():
        return
    store = get_redis()
    if not store.redis_available:
        raise RuntimeError(
            "APP_ENV=prod/stage требует живой REDIS_URL. "
            "In-memory Redis допустим только в dev/test."
        )


def health_ready_payload() -> tuple[int, dict[str, object]]:
    """SQL + честный статус Redis. In-memory в dev готов обслуживать, но это не Redis."""
    from analitik_importa.storage import Book

    db_ok = False
    try:
        Book()
        db_ok = True
    except Exception as exc:
        log_event(event="health_ready_db_failed", error=type(exc).__name__, detail=str(exc)[:200])
        db_ok = False
    backend = "unavailable"
    redis_live = False
    try:
        store = get_redis()
        backend = store.backend
        redis_live = bool(store.redis_available)
    except Exception as exc:
        log_event(event="health_ready_redis_failed", error=type(exc).__name__, detail=str(exc)[:200])
        backend = "unavailable"
        redis_live = False
    if is_production():
        ready = db_ok and redis_live
    else:
        ready = db_ok and backend in {"redis", "memory", "memory-fallback"}
    return (
        200 if ready else 503,
        {
            "ok": ready,
            "db": db_ok,
            "redis": redis_live,
            "redis_backend": backend,
        },
    )
