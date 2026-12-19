"""Демонстрационные данные только для явного демо-режима (не для обычного UI)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

DEMO_BANNER = "Демо-режим — данные демонстрационные, не из ваших магазинов и API."


def demo_inventory_rows() -> list[dict[str, Any]]:
    return [
        {"sku": "DEMO-PB-20", "name": "Пауэрбанк 20000 · демо", "physical": 120, "in_transit": 40, "value_cost": 180000, "status": "ok", "active": True, "is_demo": True},
        {"sku": "DEMO-CASE-X", "name": "Чехол MagSafe · демо", "physical": 18, "in_transit": 0, "value_cost": 12600, "status": "order", "active": True, "is_demo": True},
        {"sku": "DEMO-CABLE", "name": "Кабель USB-C · демо", "physical": 0, "in_transit": 200, "value_cost": 0, "status": "urgent", "active": True, "is_demo": True},
    ]


def demo_orders_rows() -> list[dict[str, Any]]:
    today = date.today().isoformat()
    return [
        {"id": "demo-o1", "channel": "ozon", "created": today, "sku": "DEMO-PB-20", "qty": 2, "status": "new", "sum_rub": 3980, "is_demo": True},
        {"id": "demo-o2", "channel": "wb", "created": today, "sku": "DEMO-CASE-X", "qty": 1, "status": "shipped", "sum_rub": 890, "is_demo": True},
    ]


def demo_kpi() -> dict[str, Any]:
    return {
        "revenue": 428000,
        "profit": 61200,
        "channels_live": 4,
        "shops": 6,
        "sold_units": 312,
        "stock_units": 138,
        "is_demo": True,
    }


def demo_niche_rows() -> list[dict[str, Any]]:
    return [
        {"name": "Пауэрбанки 20000", "score": 86, "verdict": "take", "is_demo": True},
        {"name": "Органайзеры для кабелей", "score": 71, "verdict": "test", "is_demo": True},
        {"name": "Держатели для телефона", "score": 58, "verdict": "skip", "is_demo": True},
    ]


def demo_ads_bundle(*, days: int = 7) -> list[Any]:
    """Статусы рекламы для демо (через channel_ads.demo_campaign_rows)."""
    from analitik_importa.clients.channel_ads import ChannelAdsStatus, demo_campaign_rows

    channels = [
        ("ozon", "Ozon", True),
        ("wb", "Wildberries", True),
        ("ym", "Яндекс.Маркет", True),
        ("avito", "Авито", False),
        ("mega", "Мегамаркет", False),
        ("ebay", "eBay", False),
        ("amazon", "Amazon", False),
    ]
    out: list[ChannelAdsStatus] = []
    for ch, label, can in channels:
        rows = demo_campaign_rows(ch, days=days)
        out.append(
            ChannelAdsStatus(
                ch,
                label,
                connected=False,
                can_manage_bids=can,
                detail="Демо-режим · демонстрационные кампании",
                rows=rows,
                is_demo=True,
            )
        )
    return out
