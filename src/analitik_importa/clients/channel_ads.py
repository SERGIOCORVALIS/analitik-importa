"""Сводка рекламы по каналам МП → единый нормализованный список строк.

По умолчанию без ключей — пустые строки (не моки). Демо-кампании только если
явно ``demo_if_empty=True`` (демо-режим UI / pytest).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from analitik_importa.config import Settings
from analitik_importa.shop_credentials import (
    channel_has_env_keys,
    iter_channel_cabinets,
    iter_ozon_performance_cabinets,
)
from analitik_importa.storage import Book


@dataclass
class ChannelAdsStatus:
    channel: str
    label: str
    connected: bool
    can_manage_bids: bool
    detail: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    is_demo: bool = False


DEMO_NOTE = "ТЕСТОВЫЕ ДАННЫЕ — не из API. Подключите ключи для живой статистики."


def _shop_label(shop: dict[str, Any] | None, fallback: str) -> str:
    if shop and shop.get("name"):
        return str(shop["name"])
    return fallback


def demo_campaign_rows(channel: str, *, days: int = 7, shop: str | None = None) -> list[dict[str, Any]]:
    """Помеченные демо-кампании для UI, когда ключей нет или stubs."""
    d2 = date.today()
    d1 = d2 - timedelta(days=max(1, days - 1))
    period = f"{d1} — {d2}"
    presets: dict[str, list[dict[str, Any]]] = {
        "ozon": [
            {"name": "Трафареты · демо SKU", "status": "Активна", "views": 42000, "clicks": 810, "spent": 12500, "orders": 38, "bid": 12.5, "bid_unit": "₽"},
            {"name": "Оплата за заказ · демо", "status": "Активна", "views": 18000, "clicks": 420, "spent": 9100, "orders": 27, "bid": 7, "bid_unit": "%"},
        ],
        "wb": [
            {"name": "Поиск · демо кампания", "status": "Активна", "views": 55000, "clicks": 1200, "spent": 15800, "orders": 44, "bid": 85, "bid_unit": "₽"},
            {"name": "Авто · демо", "status": "Пауза", "views": 12000, "clicks": 210, "spent": 3200, "orders": 6, "bid": 60, "bid_unit": "₽"},
        ],
        "ym": [
            {"name": "Буст продаж · демо SKU-A", "status": "ставка задана", "views": 9000, "clicks": 180, "spent": 4100, "orders": 11, "bid": 50, "bid_unit": "у.е."},
            {"name": "Буст продаж · демо SKU-B", "status": "ставка задана", "views": 6400, "clicks": 95, "spent": 2800, "orders": 5, "bid": 35, "bid_unit": "у.е."},
        ],
        "avito": [
            {"name": "Объявление · BBIP демо", "status": "активно", "views": 3200, "clicks": 140, "spent": 1900, "orders": 4, "bid": None, "bid_unit": ""},
            {"name": "XL + стикер · демо", "status": "активно", "views": 2100, "clicks": 88, "spent": 1200, "orders": 2, "bid": None, "bid_unit": ""},
        ],
        "mega": [
            {"name": "Каталог CPM · демо", "status": "Идёт", "views": 28000, "clicks": 360, "spent": 7400, "orders": 9, "bid": 120, "bid_unit": "CPM"},
        ],
        "ebay": [
            {"name": "Promoted Listings · демо CPS", "status": "RUNNING", "views": 15000, "clicks": 520, "spent": 6100, "orders": 18, "bid": 8, "bid_unit": "%"},
            {"name": "Promoted Priority · демо CPC", "status": "RUNNING", "views": 8700, "clicks": 310, "spent": 4500, "orders": 7, "bid": 0.35, "bid_unit": "USD"},
        ],
        "amazon": [
            {"name": "Sponsored Products · демо", "status": "ENABLED", "views": 61000, "clicks": 1450, "spent": 22000, "orders": 52, "bid": 0.85, "bid_unit": "USD"},
            {"name": "Sponsored Brands · демо", "status": "ENABLED", "views": 24000, "clicks": 480, "spent": 9800, "orders": 14, "bid": 1.2, "bid_unit": "USD"},
        ],
    }
    labels = {
        "ozon": "Ozon",
        "wb": "Wildberries",
        "ym": "Яндекс.Маркет",
        "avito": "Авито",
        "mega": "Мегамаркет",
        "ebay": "eBay",
        "amazon": "Amazon",
    }
    can_manage = {"ozon": True, "wb": True, "ym": True, "avito": False, "mega": False, "ebay": False, "amazon": False}
    shop_name = shop or f"{labels.get(channel, channel)} · демо"
    rows: list[dict[str, Any]] = []
    for i, p in enumerate(presets.get(channel, []), 1):
        rows.append(
            {
                "channel": channel,
                "channel_label": labels.get(channel, channel),
                "shop": shop_name,
                "campaign_id": f"demo-{channel}-{i}",
                "campaign_name": p["name"],
                "status": p["status"],
                "views": p["views"],
                "clicks": p["clicks"],
                "spent": p["spent"],
                "orders": p["orders"],
                "bid": p["bid"],
                "bid_unit": p["bid_unit"],
                "can_manage_bids": can_manage.get(channel, False),
                "period": period,
                "note": DEMO_NOTE,
                "is_demo": True,
            }
        )
    return rows


def _ozon_rows(s: Settings, shop_name: str, days: int) -> tuple[list[dict[str, Any]], str]:
    if not (s.ozon_perf_client_id and s.ozon_perf_client_secret):
        return [], "Нет Performance Client ID / Secret"
    if s.use_api_stubs:
        return [], "Ключи есть (stubs — живой Performance API отключён)"
    from analitik_importa.clients.ozon_performance import OzonPerformanceClient

    client = OzonPerformanceClient(s)
    camps = client.campaigns()
    d2 = date.today()
    d1 = d2 - timedelta(days=max(1, days - 1))
    daily = client.daily(d1, d2)
    agg: dict[str, dict[str, float]] = {}
    for r in daily:
        cid = str(r.get("campaign_id") or "")
        bucket = agg.setdefault(cid, {"views": 0.0, "clicks": 0.0, "spent": 0.0, "orders": 0.0})
        bucket["views"] += float(r.get("views") or 0)
        bucket["clicks"] += float(r.get("clicks") or 0)
        bucket["spent"] += float(r.get("spent") or 0)
        bucket["orders"] += float(r.get("orders") or 0)
    rows: list[dict[str, Any]] = []
    for c in camps:
        cid = str(c["id"])
        st = agg.get(cid) or {}
        rows.append(
            {
                "channel": "ozon",
                "channel_label": "Ozon",
                "shop": shop_name,
                "campaign_id": cid,
                "campaign_name": c.get("title") or cid,
                "status": c.get("state_ru") or c.get("state") or "",
                "views": st.get("views", 0),
                "clicks": st.get("clicks", 0),
                "spent": st.get("spent", 0),
                "orders": st.get("orders", 0),
                "bid": None,
                "bid_unit": "",
                "can_manage_bids": True,
                "period": f"{d1} — {d2}",
            }
        )
    return rows, f"Кампаний: {len(camps)}"


def _wb_rows(s: Settings, shop_name: str, days: int) -> tuple[list[dict[str, Any]], str]:
    if not s.wb_api_token:
        return [], "Нет WB_API_TOKEN"
    if s.use_api_stubs:
        return [], "Токен есть (stubs — advert-api отключён)"
    from analitik_importa.clients.wb_ads import WbAdsClient

    rows = WbAdsClient(s).snapshot(days=days)
    for r in rows:
        r["shop"] = shop_name
    return rows, f"Кампаний: {len(rows)}"


def _ym_rows(s: Settings, shop_name: str) -> tuple[list[dict[str, Any]], str]:
    if not (s.ym_campaign_id and s.ym_api_token):
        return [], "Нет YM_CAMPAIGN_ID / YM_API_TOKEN"
    if s.use_api_stubs:
        return [], "Ключи есть (stubs — буст API отключён)"
    from analitik_importa.clients.ym_seller import YmSellerClient

    client = YmSellerClient(s)
    try:
        bid = client.business_id()
    except Exception as exc:
        return [], f"Не удалось получить businessId: {exc}"
    # Текущие ставки API-буста
    try:
        data = client._post(f"/v2/businesses/{bid}/bids/info", {"limit": 100})
    except Exception as exc:
        return [], f"Буст/ставки: {exc}"
    result = data.get("result") or data
    bids = result.get("bids") or []
    paging = result.get("paging") or {}
    rows: list[dict[str, Any]] = []
    for b in bids:
        sku = str(b.get("sku") or b.get("offerId") or "")
        val = b.get("bid")
        rows.append(
            {
                "channel": "ym",
                "channel_label": "Яндекс.Маркет",
                "shop": shop_name,
                "campaign_id": "api-boost",
                "campaign_name": f"Буст продаж · SKU {sku}",
                "status": "ставка задана" if val else "—",
                "views": 0,
                "clicks": 0,
                "spent": 0,
                "orders": 0,
                "bid": float(val) if val is not None else None,
                "bid_unit": "у.е.",
                "can_manage_bids": True,
                "period": "текущие ставки API-буста",
                "note": "Показы/расход — в отчёте boost-consolidated кабинета ЯМ",
            }
        )
    detail = f"Ставок в API-кампании: {len(rows)}"
    if paging.get("nextPageToken"):
        detail += " (есть ещё страницы)"
    return rows, detail


def _avito_rows(s: Settings, shop_name: str) -> tuple[list[dict[str, Any]], str]:
    if not (s.avito_client_id and s.avito_client_secret):
        return [], "Нет AVITO_CLIENT_ID / SECRET"
    if s.use_api_stubs:
        return [], "Ключи есть (stubs — Promotion API отключён)"
    from analitik_importa.clients.avito_seller import AvitoSellerClient

    client = AvitoSellerClient(s)
    items = client.items(per_page=50, page=1)
    item_ids = [int(i["id"]) for i in items if i.get("id")]
    if not item_ids:
        return [], "Нет объявлений для проверки продвижения"
    try:
        with __import__("analitik_importa.http_util", fromlist=["client"]).client(timeout=30.0) as c:
            r = c.post(
                "https://api.avito.ru/promotion/v1/items/services/get",
                headers=client._headers(),
                json={"itemIds": item_ids[:100]},
            )
    except Exception as exc:
        return [], f"Promotion API: {exc}"
    if r.status_code == 403:
        return [], "Нет доступа к Promotion API (нужен scope продвижения)"
    if r.status_code >= 400:
        return [], f"Avito Promotion HTTP {r.status_code}: {(r.text or '')[:200]}"
    payload = r.json() if r.content else {}
    items_svc = payload.get("items") or payload.get("result") or []
    rows: list[dict[str, Any]] = []
    for block in items_svc if isinstance(items_svc, list) else []:
        iid = block.get("itemId") or block.get("id")
        services = block.get("services") or block.get("vas") or []
        if not services:
            continue
        for svc in services:
            slug = svc.get("slug") or svc.get("name") or "vas"
            rows.append(
                {
                    "channel": "avito",
                    "channel_label": "Авито",
                    "shop": shop_name,
                    "campaign_id": str(iid),
                    "campaign_name": f"Объявление {iid} · {slug}",
                    "status": svc.get("status") or "активно",
                    "views": 0,
                    "clicks": 0,
                    "spent": float(svc.get("price") or 0) / 100.0 if svc.get("price") else 0,
                    "orders": 0,
                    "bid": None,
                    "bid_unit": "",
                    "can_manage_bids": False,
                    "period": "активные услуги продвижения",
                    "note": "Только чтение VAS/BBIP; ставки CPC как у Ozon нет",
                }
            )
    return rows, f"Услуг продвижения: {len(rows)}"


def _mega_rows(s: Settings, shop_name: str) -> tuple[list[dict[str, Any]], str]:
    if not s.megamarket_token:
        return [], "Нет MEGAMARKET_TOKEN"
    if s.use_api_stubs:
        return [], "Токен есть (stubs — Report API ads отключён)"
    # Report API асинхронный: создаём запрос и сообщаем статус (без выдуманных цифр).
    try:
        from analitik_importa.http_util import client as http_client

        d2 = date.today()
        d1 = d2 - timedelta(days=7)
        headers = {"X-Merchant-Token": s.megamarket_token.strip(), "Content-Type": "application/json"}
        with http_client(timeout=30.0) as c:
            r = c.post(
                "https://api.megamarket.ru/api/merchantIntegration/report/v1/ads/create",
                headers=headers,
                json={"data": {"dateFrom": d1.isoformat(), "dateTo": d2.isoformat()}},
            )
        if r.status_code in (401, 403):
            return [], f"Мегамаркет Ads Report: HTTP {r.status_code} — проверьте токен/права"
        if r.status_code >= 400:
            return [], f"Мегамаркет Ads Report HTTP {r.status_code}: {(r.text or '')[:200]}"
        report_id = ((r.json() or {}).get("data") or {}).get("reportId")
        return [], (
            f"Запрошен отчёт по рекламе (reportId={report_id or '—'}, {d1}—{d2}). "
            "Скачивание CSV/XLSX — асинхронно в кабинете; управление ставками через API не доступно."
        )
    except Exception as exc:
        return [], f"Мегамаркет Report API: {exc}"


def _demo_status(
    channel: str,
    label: str,
    *,
    can_manage: bool,
    days: int,
    reason: str,
) -> ChannelAdsStatus:
    rows = demo_campaign_rows(channel, days=days)
    return ChannelAdsStatus(
        channel,
        label,
        connected=False,
        can_manage_bids=can_manage,
        detail=f"Тестовые данные · {reason}",
        rows=rows,
        is_demo=True,
    )


def collect_channel_ads(
    base: Settings,
    book: Book | None = None,
    *,
    days: int = 7,
    demo_if_empty: bool = False,
) -> list[ChannelAdsStatus]:
    """Собрать статусы и строки по всем каналам с рекламным API.

    Моки только при ``demo_if_empty=True`` (демо-режим). Иначе — пусто / живой API.
    """
    out: list[ChannelAdsStatus] = []

    # Ozon — Performance keys из реестра магазина, не из пустых полей Settings арендатора
    ozon_cabs = iter_ozon_performance_cabinets(base, book) if book else (
        [(None, base)] if (base.ozon_perf_client_id and base.ozon_perf_client_secret) else []
    )

    if ozon_cabs:
        for shop, s in ozon_cabs:
            name = _shop_label(shop, "Ozon")
            try:
                rows, detail = _ozon_rows(s, name, days)
                connected = bool(s.ozon_perf_client_id and s.ozon_perf_client_secret)
                if connected and not rows and demo_if_empty and ("stubs" in detail.lower() or s.use_api_stubs):
                    demo = demo_campaign_rows("ozon", days=days, shop=name)
                    out.append(
                        ChannelAdsStatus(
                            "ozon", "Ozon", True, True,
                            f"Тестовые данные · stubs (ключи есть, живой API выключен)",
                            demo, is_demo=True,
                        )
                    )
                else:
                    out.append(ChannelAdsStatus("ozon", "Ozon", connected, True, detail, rows, is_demo=False))
            except Exception as exc:
                out.append(ChannelAdsStatus("ozon", "Ozon", True, True, str(exc), [], is_demo=False))
    elif demo_if_empty:
        out.append(_demo_status("ozon", "Ozon", can_manage=True, days=days, reason="нет Performance-ключей"))
    else:
        out.append(ChannelAdsStatus("ozon", "Ozon", False, True, "Укажите Performance Client ID / Secret", []))

    def _one(channel: str, label: str, can_manage: bool, fn) -> None:
        cabs = iter_channel_cabinets(base, channel, book) if book else []
        if not cabs and channel_has_env_keys(base, channel):
            cabs = [(None, base)]
        if not cabs:
            if demo_if_empty:
                out.append(_demo_status(channel, label, can_manage=can_manage, days=days, reason="ключи не подключены"))
            else:
                out.append(ChannelAdsStatus(channel, label, False, can_manage, "Ключи не подключены", []))
            return
        for shop, s in cabs:
            name = _shop_label(shop, label)
            try:
                rows, detail = fn(s, name)
                if not rows and demo_if_empty and (s.use_api_stubs or "stubs" in detail.lower()):
                    demo = demo_campaign_rows(channel, days=days, shop=name)
                    out.append(
                        ChannelAdsStatus(
                            channel, label, True, can_manage,
                            f"Тестовые данные · stubs (ключи есть, живой API выключен)",
                            demo, is_demo=True,
                        )
                    )
                else:
                    out.append(ChannelAdsStatus(channel, label, True, can_manage, detail, rows, is_demo=False))
            except Exception as exc:
                out.append(ChannelAdsStatus(channel, label, True, can_manage, str(exc), [], is_demo=False))

    _one("wb", "Wildberries", True, lambda s, n: _wb_rows(s, n, days))
    _one("ym", "Яндекс.Маркет", True, lambda s, n: _ym_rows(s, n))
    _one("avito", "Авито", False, lambda s, n: _avito_rows(s, n))
    _one("mega", "Мегамаркет", False, lambda s, n: _mega_rows(s, n))

    # eBay / Amazon Ads — отдельные OAuth/Ads credentials; пока демо, если Ads-ключей нет
    ebay_ads_ready = bool(getattr(base, "ebay_user_token", "") or "")
    amazon_ads_ready = bool(
        getattr(base, "amazon_ads_client_id", "")
        and getattr(base, "amazon_ads_refresh_token", "")
    )
    # Пока полей Ads нет в Settings — всегда демо с пояснением (Browse/Creators ≠ Ads)
    if ebay_ads_ready and not base.use_api_stubs:
        out.append(
            ChannelAdsStatus(
                "ebay", "eBay", True, False,
                "eBay Marketing API (user token)",
                [], is_demo=False,
            )
        )
    elif demo_if_empty:
        out.append(
            _demo_status(
                "ebay",
                "eBay",
                can_manage=False,
                days=days,
                reason="нужен OAuth user token sell.marketing (Browse-ключи не подходят)",
            )
        )
    else:
        out.append(
            ChannelAdsStatus(
                "ebay", "eBay", False, False,
                "Promoted Listings — Marketing API OAuth sell.marketing",
                [],
            )
        )

    if amazon_ads_ready and not base.use_api_stubs:
        out.append(
            ChannelAdsStatus(
                "amazon", "Amazon", True, False,
                "Amazon Ads API (LWA + profile)",
                [], is_demo=False,
            )
        )
    elif demo_if_empty:
        out.append(
            _demo_status(
                "amazon",
                "Amazon",
                can_manage=False,
                days=days,
                reason="нужны Amazon Ads Client ID/Secret + Refresh Token + Profile ID (Creators ≠ Ads)",
            )
        )
    else:
        out.append(
            ChannelAdsStatus(
                "amazon", "Amazon", False, False,
                "Amazon Ads API отделён от Creators/Associates",
                [],
            )
        )
    return out
