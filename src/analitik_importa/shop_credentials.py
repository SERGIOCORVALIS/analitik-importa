"""Resolve marketplace API credentials per registered shop (multi-tenant-ready).

Legacy path: global keys in Settings / `.env` work only for ``LEGACY_TENANT_ID``.
Registered tenants keep seller keys in SQLite; promoting to `.env` is explicit and blocked in SaaS.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from analitik_importa.config import Settings
from analitik_importa.storage import Book
from analitik_importa.tenant import LEGACY_TENANT_ID

# Form / DB credential keys → Settings field names (same as Settings pydantic fields).
CREDENTIAL_TO_SETTINGS: dict[str, str] = {
    "ozon_client_id": "ozon_client_id",
    "ozon_api_key": "ozon_api_key",
    "ozon_perf_client_id": "ozon_perf_client_id",
    "ozon_perf_client_secret": "ozon_perf_client_secret",
    "wb_api_token": "wb_api_token",
    "ym_campaign_id": "ym_campaign_id",
    "ym_api_token": "ym_api_token",
    "megamarket_token": "megamarket_token",
    "avito_client_id": "avito_client_id",
    "avito_client_secret": "avito_client_secret",
    "aliexpress_app_key": "aliexpress_app_key",
    "aliexpress_app_secret": "aliexpress_app_secret",
    "aliexpress_access_token": "aliexpress_access_token",
    "vk_community_token": "vk_community_token",
    "vk_group_id": "vk_group_id",
    "ebay_client_id": "ebay_client_id",
    "ebay_client_secret": "ebay_client_secret",
    "ebay_marketplace_id": "ebay_marketplace_id",
    "amazon_credential_id": "amazon_credential_id",
    "amazon_credential_secret": "amazon_credential_secret",
    "amazon_partner_tag": "amazon_partner_tag",
}

# Credential keys → .env variable names (optional promote-to-default).
CREDENTIAL_TO_ENV: dict[str, str] = {
    "ozon_client_id": "OZON_CLIENT_ID",
    "ozon_api_key": "OZON_API_KEY",
    "ozon_perf_client_id": "OZON_PERF_CLIENT_ID",
    "ozon_perf_client_secret": "OZON_PERF_CLIENT_SECRET",
    "wb_api_token": "WB_API_TOKEN",
    "ym_campaign_id": "YM_CAMPAIGN_ID",
    "ym_api_token": "YM_API_TOKEN",
    "megamarket_token": "MEGAMARKET_TOKEN",
    "avito_client_id": "AVITO_CLIENT_ID",
    "avito_client_secret": "AVITO_CLIENT_SECRET",
    "aliexpress_app_key": "ALIEXPRESS_APP_KEY",
    "aliexpress_app_secret": "ALIEXPRESS_APP_SECRET",
    "aliexpress_access_token": "ALIEXPRESS_ACCESS_TOKEN",
    "vk_community_token": "VK_COMMUNITY_TOKEN",
    "vk_group_id": "VK_GROUP_ID",
    "ebay_client_id": "EBAY_CLIENT_ID",
    "ebay_client_secret": "EBAY_CLIENT_SECRET",
    "ebay_marketplace_id": "EBAY_MARKETPLACE_ID",
    "amazon_credential_id": "AMAZON_CREDENTIAL_ID",
    "amazon_credential_secret": "AMAZON_CREDENTIAL_SECRET",
    "amazon_partner_tag": "AMAZON_PARTNER_TAG",
}

# Seller-cabinet secrets and scrape cookies. Platform research keys (MPSTATS / eBay / Amazon) stay.
CABINET_SELLER_ENV_FIELDS: tuple[str, ...] = (
    "ozon_client_id",
    "ozon_api_key",
    "ozon_perf_client_id",
    "ozon_perf_client_secret",
    "wb_api_token",
    "ym_campaign_id",
    "ym_api_token",
    "megamarket_token",
    "avito_client_id",
    "avito_client_secret",
    "aliexpress_app_key",
    "aliexpress_app_secret",
    "aliexpress_access_token",
    "vk_community_token",
    "vk_group_id",
    "yandex_market_cookie",
    "amazon_cookie",
)

CHANNEL_CREDENTIAL_KEYS: dict[str, list[str]] = {
    "ozon": ["ozon_client_id", "ozon_api_key", "ozon_perf_client_id", "ozon_perf_client_secret"],
    "wb": ["wb_api_token"],
    "ym": ["ym_campaign_id", "ym_api_token"],
    "mega": ["megamarket_token"],
    "avito": ["avito_client_id", "avito_client_secret"],
    "aliexpress": ["aliexpress_app_key", "aliexpress_app_secret", "aliexpress_access_token"],
    "vk": ["vk_community_token", "vk_group_id"],
    "ebay": ["ebay_client_id", "ebay_client_secret", "ebay_marketplace_id"],
    "amazon": ["amazon_credential_id", "amazon_credential_secret", "amazon_partner_tag"],
    "site": [],
}


def patch_from_credentials(credentials: dict[str, Any] | None) -> dict[str, str]:
    """Map shop credential dict → Settings.model_copy(update=...) patch."""
    out: dict[str, str] = {}
    for key, value in (credentials or {}).items():
        field = CREDENTIAL_TO_SETTINGS.get(key)
        if field and str(value).strip():
            out[field] = str(value).strip()
    return out


def env_payload_from_credentials(credentials: dict[str, Any] | None) -> dict[str, str]:
    """Map shop credentials → .env update payload (explicit promote only)."""
    out: dict[str, str] = {}
    for key, value in (credentials or {}).items():
        env_key = CREDENTIAL_TO_ENV.get(key)
        if env_key and str(value).strip():
            out[env_key] = str(value).strip()
    return out


def settings_for_shop(base: Settings, shop: dict[str, Any]) -> Settings:
    """Overlay shop credentials onto global Settings (shop keys win)."""
    patch = patch_from_credentials(shop.get("credentials") or {})
    return base.model_copy(update=patch) if patch else base


def env_seller_keys_allowed(tenant_id: int, *, saas_mode: bool) -> bool:
    """Глобальные seller-ключи `.env` — только локальный legacy-контур, не кабинет арендатора."""
    if saas_mode:
        return False
    return int(tenant_id) == LEGACY_TENANT_ID


def settings_for_cabinet(base: Settings, tenant_id: int) -> Settings:
    """Срезать operator `.env` seller-ключи у авторизованного арендатора."""
    if env_seller_keys_allowed(tenant_id, saas_mode=base.saas_mode):
        return base
    return base.model_copy(update={field: "" for field in CABINET_SELLER_ENV_FIELDS})


def channel_has_env_keys(s: Settings, channel: str) -> bool:
    if channel == "ozon":
        return bool(s.ozon_client_id and s.ozon_api_key)
    if channel == "wb":
        return bool(s.wb_api_token)
    if channel == "ym":
        return bool(s.ym_api_token and s.ym_campaign_id)
    if channel == "mega":
        return bool(s.megamarket_token)
    if channel == "avito":
        return bool(s.avito_client_id and s.avito_client_secret)
    if channel == "aliexpress":
        return bool(s.aliexpress_app_key and s.aliexpress_app_secret)
    if channel == "vk":
        return bool(s.vk_community_token and s.vk_group_id)
    if channel == "ebay":
        return bool(s.ebay_client_id and s.ebay_client_secret)
    if channel == "amazon":
        return bool(s.amazon_credential_id and s.amazon_credential_secret and s.amazon_partner_tag)
    if channel == "site":
        return True
    return False


def fingerprint_settings(s: Settings, channel: str) -> str:
    """Stable id for deduplicating the same cabinet opened via shop vs .env."""
    keys = CHANNEL_CREDENTIAL_KEYS.get(channel, [])
    parts = [str(getattr(s, CREDENTIAL_TO_SETTINGS.get(k, k), "") or "") for k in keys]
    raw = "|".join(parts).strip("|")
    if not raw:
        return ""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def fingerprint_credentials(channel: str, credentials: dict[str, Any] | None) -> str:
    keys = CHANNEL_CREDENTIAL_KEYS.get(channel, [])
    parts = [str((credentials or {}).get(k) or "").strip() for k in keys]
    raw = "|".join(parts).strip("|")
    if not raw:
        return ""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def cabinet_channel_connected(book: Book, settings: Settings, channel: str) -> bool:
    """Канал кабинета: реестр магазина арендатора, иначе `.env` только у legacy."""
    shops = book.shops(channel=channel, active_only=True)
    if channel == "site":
        if shops:
            return True
        return env_seller_keys_allowed(book.tenant_id, saas_mode=settings.saas_mode)
    if connected_registry_shops(book, channel):
        return True
    if any(row.get("status") == "connected" and (row.get("credentials") or {}) for row in shops):
        return True
    if env_seller_keys_allowed(book.tenant_id, saas_mode=settings.saas_mode):
        return channel_has_env_keys(settings, channel)
    return False


def connected_registry_shops(
    book: Book,
    channel: str | None = None,
    *,
    user_id: int | None = None,
) -> list[dict[str, Any]]:
    rows = (
        book.shops(channel=channel, active_only=True, user_id=user_id)
        if channel
        else book.shops(active_only=True, user_id=user_id)
    )
    return [r for r in rows if r.get("status") == "connected"]


def iter_channel_cabinets(
    base: Settings,
    channel: str,
    book: Book | None = None,
) -> list[tuple[dict[str, Any] | None, Settings]]:
    """Cabinets to query for a channel: registered connected shops, else/.plus .env.

    Deduplicates identical credentials (shop matching .env is fetched once).
    Each item is (shop_row_or_None, settings_overlay). shop_row is None for pure .env.
    `.env` fallback is forbidden for registered tenants and whenever ``saas_mode`` is on.
    """
    seen: set[str] = set()
    out: list[tuple[dict[str, Any] | None, Settings]] = []

    if book is not None:
        for shop in connected_registry_shops(book, channel):
            s = settings_for_shop(base, shop)
            if not channel_has_env_keys(s, channel):
                continue
            fp = fingerprint_settings(s, channel)
            if not fp or fp in seen:
                continue
            seen.add(fp)
            out.append((shop, s))

    allow_env = book is None or env_seller_keys_allowed(book.tenant_id, saas_mode=base.saas_mode)
    if allow_env and channel_has_env_keys(base, channel):
        fp = fingerprint_settings(base, channel)
        if fp and fp not in seen:
            seen.add(fp)
            out.append((None, base))

    return out


def _shop_has_any_credentials(shop: dict[str, Any]) -> bool:
    creds = shop.get("credentials") or {}
    return any(str(value).strip() for value in creds.values())


def settings_for_channel(base: Settings, book: Book, channel: str) -> Settings:
    """Ключи кабинета канала: реестр магазина, иначе текущие Settings."""
    cabinets = iter_channel_cabinets(base, channel, book)
    if cabinets:
        return cabinets[0][1]
    for shop in book.shops(channel=channel, active_only=True):
        if _shop_has_any_credentials(shop):
            return settings_for_shop(base, shop)
    return base


def iter_ozon_performance_cabinets(
    base: Settings,
    book: Book | None = None,
) -> list[tuple[dict[str, Any] | None, Settings]]:
    """Кабинеты с Performance-ключами: магазины Ozon в реестре, затем `.env` у legacy."""
    seen: set[str] = set()
    out: list[tuple[dict[str, Any] | None, Settings]] = []

    def _perf_fp(s: Settings) -> str:
        client_id = (s.ozon_perf_client_id or "").strip()
        secret = (s.ozon_perf_client_secret or "").strip()
        if not client_id or not secret:
            return ""
        return hashlib.sha256(f"{client_id}|{secret}".encode("utf-8")).hexdigest()[:16]

    if book is not None:
        for shop in book.shops(channel="ozon", active_only=True):
            overlay = settings_for_shop(base, shop)
            fp = _perf_fp(overlay)
            if not fp or fp in seen:
                continue
            seen.add(fp)
            out.append((shop, overlay))

    allow_env = book is None or env_seller_keys_allowed(book.tenant_id, saas_mode=base.saas_mode)
    if allow_env:
        fp = _perf_fp(base)
        if fp and fp not in seen:
            out.append((None, base))
    return out


def shops_fingerprint(book: Book | None) -> str:
    """Cache-busting fingerprint of all active shop credentials."""
    if book is None:
        return ""
    payload = []
    for shop in book.shops(active_only=True):
        payload.append(
            {
                "id": shop["id"],
                "channel": shop["channel"],
                "status": shop.get("status"),
                "credentials": shop.get("credentials") or {},
            }
        )
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def merge_sum_maps(
    dst: dict[str, dict[str, float | int]],
    src: dict[str, dict[str, float | int]],
    fields: Iterable[str],
) -> None:
    """In-place sum of numeric fields per SKU key (multi-shop stock/sales)."""
    for key, row in src.items():
        agg = dst.setdefault(key, {f: 0 for f in fields})
        for f in fields:
            agg[f] = (agg.get(f) or 0) + (row.get(f) or 0)
