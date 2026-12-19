"""Periodic marketplace sync: snapshot stocks + channel status into SQLite.

UI can read last run; CLI ``analitik sync`` refreshes without opening Streamlit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from analitik_importa.config import Settings, get_settings
from analitik_importa.inventory import MpSnapshot, collect_snapshot
from analitik_importa.orders_feed import collect_orders_data
from analitik_importa.shop_credentials import (
    channel_has_env_keys,
    connected_registry_shops,
    env_seller_keys_allowed,
    iter_channel_cabinets,
)
from analitik_importa.storage import Book

# Honest capability map for the home / channels panel (P0-5).
CHANNEL_CAPABILITY: dict[str, str] = {
    "ozon": "live",  # stock + orders + finance
    "wb": "live",
    "ym": "live",  # stock + orders + order-based revenue
    "avito": "live",  # items (+ orders if order-management scope)
    "site": "live",
    "mega": "keys_only",
    "aliexpress": "not_implemented",
    "vk": "not_implemented",
    "ebay": "niche_only",  # Browse API for niche, not seller cabinet
    "amazon": "niche_only",
}

def count_live_channels(rows: list[dict[str, Any]]) -> int:
    """«Подключён» — только state=live. keys_only в этот счётчик не входит."""
    return sum(1 for row in rows if row.get("state") == "live")


def merge_channel_status_rows(
    stored: dict[str, dict[str, Any]],
    built: dict[str, dict[str, str]],
    order: tuple[str, ...] | list[str],
) -> list[dict[str, Any]]:
    """Главная: реестр сейчас важнее прошлого sync. Старый live не держим без магазина."""
    rows: list[dict[str, Any]] = []
    for channel in order:
        meta = built.get(channel)
        stored_row = stored.get(channel)
        if meta is None and stored_row is None:
            continue
        if meta is None:
            row = dict(stored_row or {})
            row["channel"] = channel
            rows.append(row)
            continue
        row = {
            "channel": channel,
            "state": meta.get("state") or "disconnected",
            "detail": meta.get("detail") or "",
            "shop_names": meta.get("shop_names") or "",
        }
        built_state = str(row["state"])
        if stored_row and built_state in {"keys_only", "live", "error"}:
            stored_state = str(stored_row.get("state") or "")
            if stored_state in {"live", "error"}:
                row["state"] = stored_state
                if stored_row.get("detail"):
                    row["detail"] = stored_row["detail"]
                if stored_row.get("shop_names"):
                    row["shop_names"] = stored_row["shop_names"]
        rows.append(row)
    return rows


CHANNEL_LABELS = {
    "ozon": "Ozon",
    "wb": "Wildberries",
    "ym": "Яндекс.Маркет",
    "mega": "Мегамаркет",
    "avito": "Авито",
    "site": "Сайт",
    "aliexpress": "AliExpress",
    "vk": "ВКонтакте",
    "ebay": "eBay",
    "amazon": "Amazon",
}


@dataclass
class SyncResult:
    run_id: int
    status: str
    detail: str
    snapshot: MpSnapshot | None = None
    orders_count: int = 0
    channels: dict[str, dict[str, str]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def _shop_names(book: Book, channel: str) -> str:
    names = [s["name"] for s in connected_registry_shops(book, channel)]
    return ", ".join(names)


def build_channel_status_map(s: Settings, book: Book, snap: MpSnapshot | None = None) -> dict[str, dict[str, str]]:
    """state: live | keys_only | not_implemented | niche_only | disconnected | error."""
    out: dict[str, dict[str, str]] = {}
    snap_conn = (snap.connected if snap else {}) or {}
    snap_errors = {e.split(":")[0].lower(): e for e in (snap.errors if snap else [])}

    for ch, capability in CHANNEL_CAPABILITY.items():
        label = CHANNEL_LABELS.get(ch, ch)
        shops = _shop_names(book, ch) if ch in ("ozon", "wb", "ym", "mega", "avito", "site") else ""
        env_ok = env_seller_keys_allowed(book.tenant_id, saas_mode=s.saas_mode)
        seller_channels = ("ozon", "wb", "ym", "mega", "avito", "site")
        has_keys = bool(env_ok and ch in seller_channels and channel_has_env_keys(s, ch))
        if ch in ("ozon", "wb", "ym", "avito"):
            # Also true if registry shop provides keys
            has_keys = has_keys or bool(iter_channel_cabinets(s, ch, book))
        if capability == "not_implemented":
            out[ch] = {"state": "not_implemented", "detail": "В меню есть лендинг; API магазина ещё не подключён", "shop_names": shops}
        elif capability == "niche_only":
            out[ch] = {
                "state": "niche_only",
                "detail": "Используется для анализа ниши, не как кабинет продавца",
                "shop_names": shops,
            }
        elif capability == "keys_only":
            if has_keys:
                out[ch] = {
                    "state": "keys_only",
                    "detail": "Ключи сохранены; остатки/заказы этого канала ещё не в едином складе",
                    "shop_names": shops,
                }
            else:
                out[ch] = {"state": "disconnected", "detail": "Ключи не заданы", "shop_names": shops}
        elif capability == "live":
            if ch == "site":
                from analitik_importa.tenant import LEGACY_TENANT_ID

                site_shops = book.shops(channel="site", active_only=True)
                if site_shops or book.tenant_id == LEGACY_TENANT_ID:
                    out[ch] = {
                        "state": "live",
                        "detail": "Заказы витрины в SQLite",
                        "shop_names": shops or "Своя витрина",
                    }
                else:
                    out[ch] = {
                        "state": "disconnected",
                        "detail": "Сайт не добавлен в реестр магазинов",
                        "shop_names": shops,
                    }
            elif snap_conn.get(ch):
                detail = "Данные в снимке остатков/продаж"
                if ch == "avito":
                    detail = "Объявления в едином складе; заказы — если включён order-management"
                out[ch] = {"state": "live", "detail": detail, "shop_names": shops}
            elif has_keys:
                # Keys present but snapshot failed or not yet pulled
                err = next((e for k, e in snap_errors.items() if ch in k or label.lower() in k), "")
                out[ch] = {
                    "state": "error" if err else "keys_only",
                    "detail": err or "Ключи есть, но в последнем снимке канал не подключён",
                    "shop_names": shops,
                }
            else:
                out[ch] = {"state": "disconnected", "detail": "Нет ключей / магазинов", "shop_names": shops}
        else:
            out[ch] = {"state": capability, "detail": "", "shop_names": shops}
    return out


def run_sync(
    book: Book | None = None,
    settings: Settings | None = None,
    *,
    window_days: int | None = None,
    pull_orders: bool = True,
) -> SyncResult:
    """Pull MP snapshot, optionally count orders, persist sync_runs + channel_status."""
    s = settings or get_settings()
    b = book or Book()
    from analitik_importa.redis_store import get_redis

    lock_name = f"sync:{b.tenant_id}"
    store = get_redis()
    if not store.try_lock(lock_name, ttl_sec=180):
        return SyncResult(
            run_id=0,
            status="error",
            detail="Синхронизация уже выполняется для этого кабинета",
        )
    try:
        return _run_sync_locked(b, s, window_days=window_days, pull_orders=pull_orders)
    finally:
        store.unlock(lock_name)


def _run_sync_locked(
    b: Book,
    s: Settings,
    *,
    window_days: int | None,
    pull_orders: bool,
) -> SyncResult:
    days = int(window_days or s.sales_window_days)
    run_id = b.start_sync_run(days)
    errors: list[str] = []
    snap: MpSnapshot | None = None
    orders_count = 0
    try:
        snap = collect_snapshot(s, days, book=b)
        errors.extend(snap.errors)
    except Exception as exc:
        errors.append(f"snapshot: {exc}")

    if pull_orders:
        try:
            order_errs: list[str] = []
            orders_count = len(
                collect_orders_data(days, s, b, on_error=lambda msg: order_errs.append(msg))
            )
            errors.extend(order_errs)
        except Exception as exc:
            errors.append(f"orders: {exc}")

    channels = build_channel_status_map(s, b, snap)
    for ch, meta in channels.items():
        b.upsert_channel_status(ch, meta["state"], meta.get("detail") or "", meta.get("shop_names") or "")

    stock_summary = {
        "ozon_skus": len(snap.ozon_stock) if snap else 0,
        "wb_skus": len(snap.wb_stock) if snap else 0,
        "ym_skus": len(snap.ym_stock) if snap else 0,
        "avito_skus": len(snap.avito_stock) if snap else 0,
        "connected": dict(snap.connected) if snap else {},
        "shop_sources": list(snap.shop_sources) if snap else [],
    }
    status = "ok" if snap and not errors else ("partial" if snap else "error")
    detail = (
        f"остатки Ozon {stock_summary['ozon_skus']} / WB {stock_summary['wb_skus']} / "
        f"YM {stock_summary['ym_skus']} / Avito {stock_summary['avito_skus']}"
        f" · заказов в ленте {orders_count}"
    )
    b.finish_sync_run(
        run_id,
        status=status,
        detail=detail,
        channels={k: v["state"] for k, v in channels.items()},
        errors=errors,
        stock=stock_summary,
        orders_count=orders_count,
    )

    # Alerts v2 — persist threshold hits from this snapshot
    try:
        from analitik_importa.alerts import evaluate_alerts, persist_alerts

        events = evaluate_alerts(b, s, snap)
        n = persist_alerts(b, events)
        if n:
            detail = f"{detail} · алертов +{n}"
            b.finish_sync_run(
                run_id,
                status=status,
                detail=detail,
                channels={k: v["state"] for k, v in channels.items()},
                errors=errors,
                stock=stock_summary,
                orders_count=orders_count,
            )
    except Exception as exc:
        errors.append(f"alerts: {exc}")

    # Messages + reviews (Ozon, WB, YM, Avito, VK, AliExpress; Mega has no API)
    try:
        from analitik_importa.communications import sync_communications

        comm = sync_communications(b, s)
        errors.extend(comm.errors)
        if comm.messages or comm.reviews:
            detail = f"{detail} · сообщений +{comm.messages} · отзывов +{comm.reviews}"
            b.finish_sync_run(
                run_id,
                status=status if not errors else ("partial" if snap else "error"),
                detail=detail,
                channels={k: v["state"] for k, v in channels.items()},
                errors=errors,
                stock=stock_summary,
                orders_count=orders_count,
            )
    except Exception as exc:
        errors.append(f"communications: {exc}")

    from analitik_importa.observability import inc

    if status == "error":
        inc("analitik_sync_fail_total")
    else:
        inc("analitik_sync_ok_total")

    return SyncResult(
        run_id=run_id,
        status=status,
        detail=detail,
        snapshot=snap,
        orders_count=orders_count,
        channels=channels,
        errors=errors,
    )
