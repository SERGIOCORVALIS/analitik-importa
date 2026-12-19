"""Параметры кабинета арендатора: не секреты и не платформенные ключи.

Seller API и MPSTATS/eBay/Amazon остаются в реестре магазинов или `.env` оператора.
Налоги, валюты, карточка магазина и пороги хранятся в SQL по ``user_id``.
"""

from __future__ import annotations

from typing import Any

from analitik_importa.config import Settings

# ENV-имена, которые кабинет арендатора может сохранить.
TENANT_PREF_ENV_KEYS: frozenset[str] = frozenset(
    {
        "CNY_RUB_RATE",
        "CARGO_PER_KG_RUB",
        "DEFAULT_WEIGHT_KG",
        "COMMISSION_WB_PCT",
        "COMMISSION_OZON_PCT",
        "COMMISSION_YM_PCT",
        "COMMISSION_AVITO_PCT",
        "ADS_PCT",
        "DEFECT_PCT",
        "TARGET_MARGIN_PCT",
        "LEAD_TIME_DAYS",
        "SAFETY_DAYS",
        "COVER_DAYS",
        "SALES_WINDOW_DAYS",
        "TAX_MODE",
        "TAX_RATE_PCT",
        "SHOP_NAME",
        "SHOP_PHONE",
        "SHOP_EMAIL",
        "SHOP_SENDER_NAME",
        "SHOP_NOTIFY_EMAIL",
        "SHOP_ORG_NAME",
        "SHOP_COUNTRY",
        "SHOP_REGION",
        "SHOP_CITY",
        "SHOP_TIMEZONE",
        "SHOP_NEXT_ORDER",
        "SHOP_CAPTCHA",
        "SHOP_RESERVE_ON",
        "SHOP_HIDE_ZERO_STOCK",
        "SHOP_MOVE_ZERO_END",
        "SHOP_AUTO_STOCK",
        "SHOP_FORBID_OVERORDER",
        "SHOP_ALLOW_RESERVE_SHORT",
        "SHOP_ORDER_LINE_COMMENTS",
        "SHOP_PHONE_SOURCE",
        "SHOP_KIT_REAL_STOCK",
        "SHOP_KIT_SUM_WAREHOUSES",
        "SHOP_ZERO_PAID",
        "SHOP_FBS_NOTIFY",
        "VAT_DEFAULT",
        "VAT_EXCISE_SUBJECT",
        "VAT_SKIP_DELIVERY",
        "CURRENCY_SITE",
        "CURRENCY_SYMBOL",
        "CURRENCY_HIDE_KOPECKS",
        "CURRENCY_SPLIT_THOUSANDS",
        "CURRENCY_ROUND_DISCOUNTS",
        "CURRENCY_WAREHOUSE",
        "CURRENCY_USE_CBR",
        "CURRENCY_MARKUP_PCT",
        "CURRENCY_ROUND_WHOLE",
        "MONITOR_AMAZON",
        "MONITOR_EBAY",
        "MONITOR_MPSTATS",
        "MONITOR_YANDEX_MARKET",
        "ALERT_STOCK_DAYS",
        "ALERT_MARGIN_PCT",
        "ALERT_PRICE_DROP_PCT",
        "CHINA_LEAD_REMIND",
        "CHINA_INCLUDE_CARGO",
    }
)


def env_key_to_field(env_key: str) -> str:
    return env_key.strip().lower()


def serialize_pref(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def coerce_pref(field: str, raw: str) -> Any:
    """Привести сохранённую строку к типу поля Settings."""
    if field not in Settings.model_fields:
        raise ValueError(f"Неизвестное поле настроек: {field}")
    annotation = Settings.model_fields[field].annotation
    text = "" if raw is None else str(raw)
    origin = getattr(annotation, "__origin__", None)
    if annotation is bool or origin is bool:
        lowered = text.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off", ""}:
            return False
        raise ValueError(f"Некорректное булево значение для {field}: {raw!r}")
    if annotation is int:
        number = float(text)
        if not number.is_integer():
            raise ValueError(f"Некорректное целое значение для {field}: {raw!r}")
        return int(number)
    if annotation is float:
        return float(text)
    return text


def overlay_tenant_prefs(base: Settings, stored: dict[str, str]) -> Settings:
    """Наложить сохранённые параметры арендатора на Settings."""
    patch: dict[str, Any] = {}
    for env_key, raw in stored.items():
        key = env_key.strip().upper()
        if key not in TENANT_PREF_ENV_KEYS:
            continue
        field = env_key_to_field(key)
        patch[field] = coerce_pref(field, raw)
    if not patch:
        return base
    return base.model_copy(update=patch)


def split_tenant_prefs(values: dict[str, object]) -> dict[str, str]:
    """Оставить только разрешённые параметры. Секреты и неизвестные ключи — ошибка."""
    cleaned: dict[str, str] = {}
    rejected: list[str] = []
    for raw_key, value in values.items():
        key = str(raw_key).strip().upper()
        if key not in TENANT_PREF_ENV_KEYS:
            rejected.append(key)
            continue
        cleaned[key] = serialize_pref(value)
    if rejected:
        raise ValueError(
            "Эти ключи нельзя сохранить в настройках аккаунта: "
            + ", ".join(sorted(rejected))
            + ". API магазина — в «Регистрация магазинов»."
        )
    return cleaned
