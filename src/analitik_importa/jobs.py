"""Фоновые тики: истекшие платежи, сессии и ограниченный sync арендаторов.

Полный обход всех кабинетов за один тик не делается: пачка ``JOBS_SYNC_BATCH``.
Статус ``paid`` тик не ставит.
"""

from __future__ import annotations

import logging
from typing import Any

from analitik_importa.cabinet_settings import settings_for_tenant
from analitik_importa.config import get_settings
from analitik_importa.storage import Book
from analitik_importa.sync_service import run_sync
from analitik_importa.tenant import bind_tenant, reset_tenant

_SYNC_CURSOR_KEY = "ai:jobs:sync_cursor"
_LOG = logging.getLogger(__name__)


def _read_cursor() -> int:
    from analitik_importa.redis_store import get_redis

    raw = get_redis().get_json(_SYNC_CURSOR_KEY)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return -1


def _write_cursor(user_id: int) -> None:
    from analitik_importa.redis_store import get_redis

    get_redis().set_json(_SYNC_CURSOR_KEY, int(user_id), ttl_sec=7 * 24 * 3600)


def sync_tenant_batch(book: Book, *, batch: int | None = None) -> dict[str, int]:
    """Синхронизировать следующую пачку арендаторов с активными магазинами и живым тарифом."""
    limit = get_settings().jobs_sync_batch if batch is None else int(batch)
    if limit <= 0:
        return {"sync_attempted": 0, "sync_ok": 0, "sync_error": 0, "sync_skipped": 0}

    after_id = _read_cursor()
    tenant_ids = book.tenant_ids_with_active_shops(after_id=after_id, limit=limit)
    if not tenant_ids and after_id >= 0:
        tenant_ids = book.tenant_ids_with_active_shops(after_id=-1, limit=limit)
    if not tenant_ids:
        return {"sync_attempted": 0, "sync_ok": 0, "sync_error": 0, "sync_skipped": 0}

    ok = 0
    err = 0
    skipped = 0
    last_id = tenant_ids[-1]
    for tenant_id in tenant_ids:
        token = bind_tenant(tenant_id)
        try:
            scoped = book.for_user(tenant_id)
            settings = settings_for_tenant(scoped, tenant_id)
            result = run_sync(scoped, settings, pull_orders=True)
            if result.status == "error" and "уже выполняется" in (result.detail or ""):
                skipped += 1
            elif result.status == "error":
                err += 1
            else:
                ok += 1
        except Exception:
            _LOG.exception("tenant sync failed user_id=%s", tenant_id)
            err += 1
        finally:
            reset_tenant(token)
    _write_cursor(last_id)
    return {
        "sync_attempted": len(tenant_ids),
        "sync_ok": ok,
        "sync_error": err,
        "sync_skipped": skipped,
    }


def tick(book: Book | None = None) -> dict[str, int]:
    b = book or Book()
    from analitik_importa.observability import inc

    expired = b.expire_pending_payments()
    purged = b.purge_expired_sessions()
    if expired:
        inc("analitik_payments_expired_total", float(expired))
    result = {
        "payments_expired": expired,
        "sessions_purged": purged,
    }
    result.update(sync_tenant_batch(b))
    return result


def format_tick(result: dict[str, Any]) -> str:
    return (
        f"jobs tick: payments_expired={int(result.get('payments_expired') or 0)} "
        f"sessions_purged={int(result.get('sessions_purged') or 0)} "
        f"sync_attempted={int(result.get('sync_attempted') or 0)} "
        f"sync_ok={int(result.get('sync_ok') or 0)} "
        f"sync_error={int(result.get('sync_error') or 0)} "
        f"sync_skipped={int(result.get('sync_skipped') or 0)}"
    )
