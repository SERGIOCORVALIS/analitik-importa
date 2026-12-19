"""Alerts v2: evaluate thresholds and persist to alerts_log (no invented metrics)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from analitik_importa.config import Settings
from analitik_importa.inventory import MpSnapshot, STATUS_EMPTY, STATUS_ORDER, STATUS_URGENT, build_inventory
from analitik_importa.storage import Book


@dataclass
class AlertEvent:
    level: str
    kind: str
    message: str
    sku: str = ""
    meta: dict[str, Any] | None = None


def evaluate_alerts(
    book: Book,
    settings: Settings,
    snap: MpSnapshot | None,
    *,
    margin_pct: float | None = None,
    revenue: float = 0.0,
) -> list[AlertEvent]:
    """Build alert events from snapshot inventory + optional monthly margin."""
    s = settings
    events: list[AlertEvent] = []
    if snap is None:
        return events

    rows = build_inventory(book, snap, s)
    today = date.today().isoformat()

    for r in rows:
        if not r.get("active"):
            continue
        sku = str(r["sku"])
        days = r.get("days_cover")
        if days is not None and days <= float(s.alert_stock_days):
            events.append(
                AlertEvent(
                    "mid" if r["status"] != STATUS_URGENT else "high",
                    "stock_days",
                    f"Остаток ≤ {s.alert_stock_days} дн. у {sku} (покрытие {days:.0f} дн.)",
                    sku=sku,
                    meta={"days_cover": days, "status": r["status"]},
                )
            )
        if r["status"] in (STATUS_URGENT, STATUS_ORDER):
            events.append(
                AlertEvent(
                    "high" if r["status"] == STATUS_URGENT else "mid",
                    "reorder",
                    f"{r['status']}: {sku} — дозаказать {r.get('order_qty') or 0} шт",
                    sku=sku,
                )
            )
        if r["status"] == STATUS_EMPTY and r.get("physical", 0) <= 0:
            events.append(AlertEvent("info", "empty", f"Нет в наличии: {sku}", sku=sku))

    if s.china_lead_remind:
        late = [
            p
            for p in book.purchases()
            if p["status"] in ("ordered", "in_transit") and p["eta"] and p["eta"] < today
        ]
        if late:
            events.append(
                AlertEvent(
                    "mid",
                    "china_eta",
                    f"Просрочен приход по {len(late)} закупкам из Китая",
                    meta={"count": len(late)},
                )
            )

    if margin_pct is not None and revenue > 0 and margin_pct < float(s.alert_margin_pct):
        events.append(
            AlertEvent(
                "mid",
                "margin",
                f"Маржа {margin_pct:.0f}% ниже порога {s.alert_margin_pct:g}%",
                meta={"margin_pct": margin_pct, "threshold": s.alert_margin_pct},
            )
        )

    # Price-drop placeholder signal: compare Avito/Ozon listed price vs catalog cost markup
    # Only when both price and cost exist — never invents competitor history.
    drop_thr = float(s.alert_price_drop_pct)
    if drop_thr > 0:
        for r in rows:
            cost = float(r.get("cost_rub") or 0)
            price = r.get("price")
            if not cost or not price or price <= 0:
                continue
            # If retail is below cost * (1 + target-ish), warn — proxy until we store price history.
            floor = cost * (1.0 + float(s.target_margin_pct) / 100.0)
            if price < floor * (1.0 - drop_thr / 100.0):
                events.append(
                    AlertEvent(
                        "mid",
                        "price_vs_target",
                        f"Цена {r['sku']} {price:.0f} ₽ сильно ниже цели от себестоимости "
                        f"(порог падения {drop_thr:g}%)",
                        sku=str(r["sku"]),
                        meta={"price": price, "cost": cost, "floor": floor},
                    )
                )
    return events


def persist_alerts(book: Book, events: list[AlertEvent], *, dedupe_hours: int = 12) -> int:
    """Write new alerts; skip duplicates of same kind+sku in recent window (simple)."""
    recent = book.recent_alerts(200, unacked_only=False)
    seen = {(a.get("kind"), a.get("sku"), a.get("message")) for a in recent[:80]}
    written = 0
    for e in events:
        key = (e.kind, e.sku, e.message)
        if key in seen:
            continue
        book.add_alert(e.kind, e.message, level=e.level, sku=e.sku, meta=e.meta)
        seen.add(key)
        written += 1
    return written
