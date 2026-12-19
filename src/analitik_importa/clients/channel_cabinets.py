"""Lightweight cabinet clients for Yandex Market, Megamarket and Avito.

Real Partner / Partner API keys are stored in Settings. Connection checks validate
that credentials are present and optionally ping a public/status endpoint when
possible. We never invent sales numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from analitik_importa.config import Settings
from analitik_importa.http_util import as_runtime, client as http_client


@dataclass
class CabinetStatus:
    channel: str
    connected: bool
    label: str
    detail: str
    cabinet_url: str


def ym_status(s: Settings) -> CabinetStatus:
    has = bool(s.ym_campaign_id.strip() and s.ym_api_token.strip())
    detail = "Ключи сохранены" if has else "Укажите Campaign ID и Api-Key"
    if has and not s.use_api_stubs:
        try:
            # Partner API campaign info (read-only smoke).
            headers = {"Api-Key": s.ym_api_token, "Content-Type": "application/json"}
            url = f"https://api.partner.market.yandex.ru/v2/campaigns/{s.ym_campaign_id}"
            with http_client(timeout=20.0) as c:
                r = c.get(url, headers=headers)
            if r.status_code in (200, 401, 403):
                if r.status_code == 200:
                    data = r.json() if r.content else {}
                    name = ((data.get("campaign") or {}).get("domain") or s.ym_campaign_id)
                    detail = f"Кабинет отвечает · {name}"
                else:
                    detail = f"Ключи есть, API ответил HTTP {r.status_code} — проверьте права токена"
            else:
                detail = f"HTTP {r.status_code}: {(r.text or '')[:180]}"
        except httpx.HTTPError as exc:
            detail = f"Сеть: {as_runtime(exc, 'Яндекс.Маркет')}"
    elif has and s.use_api_stubs:
        detail = "Ключи сохранены (режим stubs — живой ping отключён)"
    return CabinetStatus(
        channel="ym",
        connected=has,
        label="Яндекс.Маркет",
        detail=detail,
        cabinet_url="https://partner.market.yandex.ru/",
    )


def megamarket_status(s: Settings) -> CabinetStatus:
    has = bool(s.megamarket_token.strip())
    detail = "Токен сохранён" if has else "Укажите API-токен Мегамаркета"
    if has and not s.use_api_stubs:
        try:
            headers = {"Authorization": s.megamarket_token, "Content-Type": "application/json"}
            # Merchant API smoke — endpoint may vary by кабинет; treat 401/403 as auth signal.
            with http_client(timeout=20.0) as c:
                r = c.get("https://partner.megamarket.ru/api/market/v1/orderService/order/get", headers=headers)
            if r.status_code in (200, 400, 401, 403, 404, 405):
                detail = (
                    "Кабинет доступен"
                    if r.status_code in (200, 400, 404, 405)
                    else f"Токен есть, API HTTP {r.status_code} — проверьте права"
                )
            else:
                detail = f"HTTP {r.status_code}: {(r.text or '')[:180]}"
        except httpx.HTTPError as exc:
            detail = f"Сеть: {as_runtime(exc, 'Мегамаркет')}"
    elif has and s.use_api_stubs:
        detail = "Токен сохранён (режим stubs — живой ping отключён)"
    return CabinetStatus(
        channel="mega",
        connected=has,
        label="Мегамаркет",
        detail=detail,
        cabinet_url="https://partner.megamarket.ru/",
    )


def avito_status(s: Settings) -> CabinetStatus:
    has = bool(s.avito_client_id.strip() and s.avito_client_secret.strip())
    detail = "Client ID/Secret сохранены" if has else "Укажите Client ID и Client Secret"
    if has and not s.use_api_stubs:
        try:
            with http_client(timeout=20.0) as c:
                r = c.post(
                    "https://api.avito.ru/token",
                    data={
                        "grant_type": "client_credentials",
                        "client_id": s.avito_client_id,
                        "client_secret": s.avito_client_secret,
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
            if r.status_code == 200 and (r.json() or {}).get("access_token"):
                detail = "Авторизация OK · токен получен"
            elif r.status_code in (400, 401, 403):
                detail = f"Ошибка авторизации HTTP {r.status_code} — проверьте Client ID/Secret"
            else:
                detail = f"HTTP {r.status_code}: {(r.text or '')[:180]}"
        except httpx.HTTPError as exc:
            detail = f"Сеть: {as_runtime(exc, 'Авито')}"
    elif has and s.use_api_stubs:
        detail = "Ключи сохранены (режим stubs — живой ping отключён)"
    return CabinetStatus(
        channel="avito",
        connected=has,
        label="Авито",
        detail=detail,
        cabinet_url="https://www.avito.ru/professionals",
    )


def all_extra_statuses(s: Settings) -> list[CabinetStatus]:
    return [ym_status(s), megamarket_status(s), avito_status(s)]


def channel_snapshot(s: Settings, book: Any | None = None) -> dict[str, Any]:
    if book is not None:
        from analitik_importa.shop_credentials import cabinet_channel_connected

        return {
            "ozon": cabinet_channel_connected(book, s, "ozon"),
            "wb": cabinet_channel_connected(book, s, "wb"),
            "ym": cabinet_channel_connected(book, s, "ym"),
            "mega": cabinet_channel_connected(book, s, "mega"),
            "avito": cabinet_channel_connected(book, s, "avito"),
            "site": cabinet_channel_connected(book, s, "site"),
        }
    return {
        "ozon": bool(s.ozon_client_id and s.ozon_api_key),
        "wb": bool(s.wb_api_token),
        "ym": bool(s.ym_campaign_id and s.ym_api_token),
        "mega": bool(s.megamarket_token),
        "avito": bool(s.avito_client_id and s.avito_client_secret),
        "site": True,
    }
