"""Unified marketplace + site order lines (no Streamlit dependency)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from analitik_importa.config import Settings
from analitik_importa.shop_credentials import iter_channel_cabinets
from analitik_importa.storage import SITE_ORDER_STATUSES, Book

_OZON_STATUS_RU = {
    "awaiting_registration": "Ожидает регистрации",
    "acceptance_in_progress": "Идёт приёмка",
    "awaiting_approve": "Ожидает подтверждения",
    "awaiting_packaging": "Ожидает упаковки",
    "awaiting_deliver": "Ожидает отгрузки",
    "delivering": "Доставляется",
    "driver_pickup": "У водителя",
    "delivered": "Доставлен",
    "cancelled": "Отменён",
    "canceled": "Отменён",
    "not_accepted": "Не принят на сортировке",
    "arbitration": "Арбитраж",
    "client_arbitration": "Клиентский арбитраж",
    "sent_by_seller": "Отправлен продавцом",
}


def ozon_status_label(raw: str) -> str:
    key = (raw or "").strip().lower()
    return _OZON_STATUS_RU.get(key, raw or "—")


def collect_orders_data(
    days: int,
    settings: Settings,
    book: Book,
    *,
    site_shop_name: str = "Своя витрина",
    on_error: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    """WB + Ozon postings + YM + site orders for all cabinets."""
    s = settings
    b = book
    rows: list[dict[str, Any]] = []
    cutoff = date.today() - timedelta(days=int(days))
    warn = on_error or (lambda _msg: None)

    for shop, cabinet in iter_channel_cabinets(s, "wb", b):
        label = (shop or {}).get("name") if shop else "Wildberries (.env)"
        try:
            from analitik_importa.clients.wb_seller import WbSellerClient

            for o in WbSellerClient(cabinet).orders(days):
                rows.append(
                    {
                        "date": o["date"],
                        "channel": "Wildberries",
                        "shop": label,
                        "scheme": "FBO/FBS",
                        "sku": o["sku"],
                        "name": "",
                        "price": o["price"],
                        "qty": 1,
                        "status": "Отменён" if o.get("cancelled") else "Заказ",
                        "customer": "",
                        "posting_number": "",
                        "order_id": "",
                    }
                )
        except Exception as exc:
            warn(f"WB заказы ({label}): {exc}")

    for shop, cabinet in iter_channel_cabinets(s, "ozon", b):
        label = (shop or {}).get("name") if shop else "Ozon (.env)"
        try:
            from analitik_importa.clients.ozon_seller import OzonSellerClient

            for o in OzonSellerClient(cabinet).orders(days):
                created = (o.get("date") or "")[:10]
                try:
                    if created and date.fromisoformat(created) < cutoff:
                        continue
                except ValueError:
                    pass
                rows.append(
                    {
                        "date": created,
                        "channel": "Ozon",
                        "shop": label,
                        "scheme": o.get("scheme") or "FBO/FBS",
                        "sku": o.get("sku") or "",
                        "name": o.get("name") or "",
                        "price": float(o.get("price") or 0),
                        "qty": int(o.get("qty") or 1),
                        "status": ozon_status_label(str(o.get("status") or "")),
                        "customer": "",
                        "posting_number": o.get("posting_number") or "",
                        "order_id": o.get("order_id") or o.get("posting_number") or "",
                    }
                )
        except Exception as exc:
            warn(f"Ozon заказы ({label}): {exc}")

    for shop, cabinet in iter_channel_cabinets(s, "ym", b):
        label = (shop or {}).get("name") if shop else "Яндекс.Маркет (.env)"
        try:
            from analitik_importa.clients.ym_seller import YmSellerClient

            for o in YmSellerClient(cabinet).orders(days):
                created = (o.get("date") or "")[:10]
                try:
                    if created and date.fromisoformat(created) < cutoff:
                        continue
                except ValueError:
                    pass
                status = str(o.get("status") or "")
                if o.get("cancelled"):
                    status = "CANCELLED"
                rows.append(
                    {
                        "date": created,
                        "channel": "Яндекс.Маркет",
                        "shop": label,
                        "scheme": o.get("scheme") or "FBY/FBS",
                        "sku": o.get("sku") or "",
                        "name": o.get("name") or "",
                        "price": float(o.get("price") or 0),
                        "qty": int(o.get("qty") or 1),
                        "status": status,
                        "customer": "",
                        "posting_number": o.get("posting_number") or o.get("order_id") or "",
                        "order_id": o.get("order_id") or "",
                    }
                )
        except Exception as exc:
            warn(f"Яндекс.Маркет заказы ({label}): {exc}")

    for shop, cabinet in iter_channel_cabinets(s, "avito", b):
        label = (shop or {}).get("name") if shop else "Авито (.env)"
        try:
            from analitik_importa.clients.avito_seller import AvitoSellerClient

            for o in AvitoSellerClient(cabinet).orders(days):
                created = (o.get("date") or "")[:10]
                try:
                    if created and date.fromisoformat(created) < cutoff:
                        continue
                except ValueError:
                    pass
                rows.append(
                    {
                        "date": created,
                        "channel": "Авито",
                        "shop": label,
                        "scheme": o.get("scheme") or "Avito",
                        "sku": o.get("sku") or "",
                        "name": o.get("name") or "",
                        "price": float(o.get("price") or 0),
                        "qty": int(o.get("qty") or 1),
                        "status": str(o.get("status") or ("Отменён" if o.get("cancelled") else "Заказ")),
                        "customer": "",
                        "posting_number": o.get("posting_number") or o.get("order_id") or "",
                        "order_id": o.get("order_id") or "",
                    }
                )
        except Exception as exc:
            # Order-management often needs extra scope — surface but don't break feed.
            warn(f"Авито заказы ({label}): {exc}")

    for o in b.site_orders():
        created = (o["created"] or "")[:10]
        try:
            if created and date.fromisoformat(created) < cutoff:
                continue
        except ValueError:
            pass
        rows.append(
            {
                "date": created,
                "channel": "Сайт",
                "shop": site_shop_name,
                "scheme": "DBS",
                "sku": o["sku"],
                "name": "",
                "price": float(o["price_rub"]) * int(o["qty"]),
                "qty": o.get("qty"),
                "status": SITE_ORDER_STATUSES.get(o["status"], o["status"]),
                "customer": o.get("customer_name") or o.get("phone") or "",
                "order_id": o.get("id"),
                "posting_number": "",
                "note": o.get("note") or "",
            }
        )
    rows.sort(key=lambda r: (r.get("date") or "", r.get("posting_number") or ""), reverse=True)
    return rows
