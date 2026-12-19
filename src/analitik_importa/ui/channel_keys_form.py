"""Единый блок ключей + статуса для страниц каналов МП.

Ключи пишутся в реестр магазинов (таблица shops) — тот же, что «Регистрация магазинов».
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from analitik_importa.config import Settings
from analitik_importa.shop_credentials import (
    channel_has_env_keys,
    settings_for_shop,
)
from analitik_importa.storage import SHOP_CHANNELS, Book
from analitik_importa.ui.common import _snapshot, badge, book, settings

# (credential_key, label, secret?)
CHANNEL_KEY_FIELDS: dict[str, list[tuple[str, str, bool]]] = {
    "ozon": [
        ("ozon_client_id", "Client-Id", False),
        ("ozon_api_key", "API-ключ Seller API", True),
        ("ozon_perf_client_id", "Performance Client ID (необязательно)", False),
        ("ozon_perf_client_secret", "Performance Secret (необязательно)", True),
    ],
    "wb": [("wb_api_token", "Токен Wildberries API", True)],
    "ym": [
        ("ym_campaign_id", "Campaign ID", False),
        ("ym_api_token", "Api-Key", True),
    ],
    "mega": [("megamarket_token", "API-токен Мегамаркета", True)],
    "avito": [
        ("avito_client_id", "Client ID", False),
        ("avito_client_secret", "Client Secret", True),
    ],
    "aliexpress": [
        ("aliexpress_app_key", "App Key", False),
        ("aliexpress_app_secret", "App Secret", True),
        ("aliexpress_access_token", "Access Token", True),
    ],
    "vk": [
        ("vk_community_token", "Ключ доступа сообщества", True),
        ("vk_group_id", "ID группы / сообщества", False),
    ],
    "ebay": [
        ("ebay_client_id", "Client ID (App ID)", False),
        ("ebay_client_secret", "Client Secret (Cert ID)", True),
        ("ebay_marketplace_id", "Marketplace ID", False),
    ],
    "amazon": [
        ("amazon_credential_id", "Credential ID", False),
        ("amazon_credential_secret", "Credential Secret", True),
        ("amazon_partner_tag", "Partner Tag", False),
    ],
    "site": [],
}

# Понятные инструкции: что за ключ и куда нажать в кабинете МП.
CHANNEL_KEY_GUIDES: dict[str, dict[str, Any]] = {
    "wb": {
        "headline": "Куда ввести ключ Wildberries",
        "what": (
            "Нужен один токен API продавца. Его достаточно, чтобы подтянуть карточки, "
            "остатки на складах WB и заказы."
        ),
        "steps": [
            "Откройте seller.wildberries.ru и войдите в свой кабинет продавца.",
            "Справа сверху нажмите на профиль → «Настройки» → «Доступ к API».",
            "Нажмите «Создать новый токен». Тип — «Базовый».",
            "Отметьте категории: Контент, Статистика, Аналитика, Цены и скидки. "
            "Включите «Только на чтение».",
            "Скопируйте токен и вставьте в поле «Токен Wildberries API» ниже.",
            "Нажмите «Сохранить ключи» — статус станет «Подключён», данные магазина появятся на этой странице.",
        ],
        "keys_url": "https://seller.wildberries.ru/supplier-settings/access-to-api",
    },
    "ozon": {
        "headline": "Куда ввести ключи Ozon",
        "what": (
            "Нужны Client-Id и API-ключ Seller API. По ним загружаются товары, остатки FBO/FBS и продажи. "
            "Performance-ключи — только если нужна реклама."
        ),
        "steps": [
            "Откройте seller.ozon.ru → «Настройки» → «Seller API».",
            "Создайте ключ с правами на товары, остатки и финансы (чтение).",
            "Скопируйте Client-Id в поле «Client-Id», API-ключ — в «API-ключ Seller API».",
            "Нажмите «Сохранить ключи». На этой же странице появятся каталог и остатки.",
        ],
        "keys_url": "https://seller.ozon.ru/app/settings/api-keys",
    },
    "ym": {
        "headline": "Куда ввести ключи Яндекс.Маркета",
        "what": "Нужны Campaign ID магазина и Api-Key из кабинета партнёра.",
        "steps": [
            "Откройте partner.market.yandex.ru и выберите магазин.",
            "Campaign ID видно в адресной строке и в карточке магазина — вставьте в поле «Campaign ID».",
            "«Настройки» → API / модули → создайте Api-Key (чтение заказов и остатков) → вставьте в «Api-Key».",
            "Нажмите «Сохранить ключи».",
        ],
        "keys_url": "https://partner.market.yandex.ru/",
    },
    "mega": {
        "headline": "Куда ввести ключ Мегамаркета",
        "what": "Нужен API-токен мерчанта из партнёрского кабинета Мегамаркета.",
        "steps": [
            "Откройте partner.megamarket.ru и войдите в кабинет продавца.",
            "Найдите раздел интеграции / API и скопируйте токен доступа.",
            "Вставьте токен в поле «API-токен Мегамаркета» ниже.",
            "Нажмите «Сохранить ключи» — статус на этой странице станет «Подключён».",
        ],
        "keys_url": "https://partner.megamarket.ru/",
    },
    "avito": {
        "headline": "Куда ввести ключи Авито",
        "what": "Нужны Client ID и Client Secret приложения на developers.avito.ru.",
        "steps": [
            "Откройте developers.avito.ru и создайте приложение (grant: client_credentials).",
            "Скопируйте Client ID и Client Secret в поля ниже.",
            "Нажмите «Сохранить ключи».",
        ],
        "keys_url": "https://developers.avito.ru/",
    },
    "aliexpress": {
        "headline": "Куда ввести ключи AliExpress",
        "what": "Ключи Open Platform: App Key, App Secret и Access Token продавца.",
        "steps": [
            "Откройте openservice.aliexpress.com / кабинет разработчика и создайте приложение.",
            "Скопируйте App Key, App Secret и Access Token в поля ниже.",
            "Нажмите «Сохранить ключи». Live-обмен данными подключается по мере готовности API.",
        ],
        "keys_url": "https://openservice.aliexpress.com/",
    },
    "vk": {
        "headline": "Куда ввести ключи ВКонтакте",
        "what": "Ключ доступа сообщества и ID группы для витрины / сообщений.",
        "steps": [
            "Откройте сообщество ВК → «Управление» → «Работа с API».",
            "Создайте ключ доступа с нужными правами и скопируйте его в «Ключ доступа сообщества».",
            "ID группы укажите в поле «ID группы / сообщества» (число без минуса или как в кабинете).",
            "Нажмите «Сохранить ключи».",
        ],
        "keys_url": "https://vk.com/groups?tab=admin",
    },
    "ebay": {
        "headline": "Куда ввести ключи eBay",
        "what": (
            "Client ID и Client Secret приложения Browse API. Это сигнал цены/каталога для анализа ниши, "
            "не кабинет продавца РФ."
        ),
        "steps": [
            "Зарегистрируйтесь на developer.ebay.com и создайте приложение с Browse API.",
            "Скопируйте App ID → «Client ID», Cert ID → «Client Secret».",
            "Marketplace ID обычно EBAY_US — оставьте или укажите свой.",
            "Нажмите «Сохранить ключи».",
        ],
        "keys_url": "https://developer.ebay.com/my/keys",
    },
    "amazon": {
        "headline": "Куда ввести ключи Amazon",
        "what": (
            "Credential ID, Secret и Partner Tag из Amazon Associates (Creators / Product Advertising API). "
            "Это каталожный сигнал, не Seller Central РФ."
        ),
        "steps": [
            "Войдите в Amazon Associates → Tools → Product Advertising / Creators API.",
            "Скопируйте Credential ID, Secret и Partner Tag в поля ниже.",
            "Нажмите «Сохранить ключи».",
        ],
        "keys_url": "https://affiliate-program.amazon.com/",
    },
}


DEFAULT_SHOP_NAMES: dict[str, str] = {
    "ozon": "Ozon",
    "wb": "Wildberries",
    "ym": "Яндекс.Маркет",
    "mega": "Мегамаркет",
    "avito": "Авито",
    "aliexpress": "AliExpress",
    "vk": "ВКонтакте",
    "ebay": "eBay",
    "amazon": "Amazon",
}


def verify_channel_credentials(channel: str, credentials: dict[str, str], base: Settings) -> tuple[bool, str]:
    """Ping API when possible; never invent sales."""
    s = settings_for_shop(base, {"credentials": credentials})
    try:
        if channel == "ozon":
            if not (s.ozon_client_id and s.ozon_api_key):
                return False, "Укажите Client-Id и API-ключ Ozon"
            if s.use_api_stubs:
                return True, "Ключи сохранены (stubs — живой ping отключён)"
            from analitik_importa.clients.ozon_seller import OzonSellerClient

            r = OzonSellerClient(s).check()
            if not r.get("ok"):
                return False, str(r.get("error") or "Ozon: проверка не прошла")
            return True, f"{r.get('company') or 'Ozon'}, товаров: {r.get('products')}"
        if channel == "wb":
            if not s.wb_api_token:
                return False, "Укажите токен Wildberries"
            if s.use_api_stubs:
                return True, "Токен сохранён (stubs — живой ping отключён)"
            from analitik_importa.clients.wb_seller import WbSellerClient

            r = WbSellerClient(s).check()
            if not r.get("ok"):
                return False, str(r.get("error") or "Wildberries: проверка не прошла")
            return True, r.get("name") or "OK"
        if channel == "ym":
            from analitik_importa.clients.channel_cabinets import ym_status

            stt = ym_status(s)
            return stt.connected, stt.detail
        if channel == "mega":
            from analitik_importa.clients.channel_cabinets import megamarket_status

            stt = megamarket_status(s)
            return stt.connected, stt.detail
        if channel == "avito":
            if not (s.avito_client_id and s.avito_client_secret):
                return False, "Укажите Avito Client ID и Secret"
            if s.use_api_stubs:
                return True, "Ключи сохранены (stubs — живой ping отключён)"
            try:
                from analitik_importa.clients.avito_seller import AvitoSellerClient

                r = AvitoSellerClient(s).check()
                return True, f"Токен OK · объявлений (sample): {r.get('items_sample')}"
            except Exception:
                from analitik_importa.clients.channel_cabinets import avito_status

                stt = avito_status(s)
                return stt.connected, stt.detail
        if channel == "aliexpress":
            if not (s.aliexpress_app_key and s.aliexpress_app_secret):
                return False, "Укажите App Key и App Secret"
            return True, "Ключи AliExpress сохранены в реестре магазинов"
        if channel == "vk":
            if not (s.vk_community_token and s.vk_group_id):
                return False, "Укажите ключ сообщества и ID группы"
            return True, "Ключи ВКонтакте сохранены в реестре магазинов"
        if channel == "ebay":
            if not (s.ebay_client_id and s.ebay_client_secret):
                return False, "Укажите Client ID и Client Secret eBay"
            return True, "Ключи eBay сохранены (каталожный сигнал)"
        if channel == "amazon":
            if not (s.amazon_credential_id and s.amazon_credential_secret and s.amazon_partner_tag):
                return False, "Укажите Credential ID, Secret и Partner Tag"
            return True, "Ключи Amazon сохранены (каталожный сигнал)"
        if channel == "site":
            return True, "Канал сайта без внешних API-ключей"
    except Exception as exc:
        return False, str(exc)
    return False, "Неизвестный канал"


def _shops_owner_id() -> int | None:
    """Привязка кабинетов МП к аккаунту (не к отдельному login на магазин)."""
    try:
        from analitik_importa.ui.account import current_user_id, is_demo_mode

        if is_demo_mode():
            return None
        return current_user_id()
    except Exception:
        return None


def primary_shop(b: Book, channel: str, *, user_id: int | None = None) -> dict[str, Any] | None:
    uid = user_id if user_id is not None else _shops_owner_id()
    rows = b.shops(channel=channel, active_only=True, user_id=uid)
    return rows[0] if rows else None


def upsert_channel_credentials(
    b: Book,
    channel: str,
    credentials: dict[str, str],
    *,
    base: Settings | None = None,
    user_id: int | None = None,
) -> tuple[int, bool, str]:
    """Create or update the primary shop row for this channel in the registry."""
    if channel not in SHOP_CHANNELS:
        raise ValueError(f"Неизвестный канал: {channel}")
    base = base or settings()
    uid = user_id if user_id is not None else _shops_owner_id()
    clean = {k: (v or "").strip() for k, v in credentials.items()}
    ok, detail = verify_channel_credentials(channel, clean, base)
    status = "connected" if ok else "error"
    shop = primary_shop(b, channel, user_id=uid)
    if shop:
        b.update_shop(shop["id"], credentials=clean, status=status, last_check_detail=detail)
        return int(shop["id"]), ok, detail
    name = DEFAULT_SHOP_NAMES.get(channel, SHOP_CHANNELS.get(channel, channel))
    sid = b.add_shop(
        name, channel, credentials=clean, status=status, note="из страницы канала", user_id=uid
    )
    b.update_shop(sid, last_check_detail=detail)
    return sid, ok, detail


def channel_settings(channel: str) -> Settings:
    """Settings overlay: registry shop keys win, then .env."""
    from analitik_importa.shop_credentials import settings_for_channel

    return settings_for_channel(settings(), book(), channel)


def channel_is_connected(channel: str) -> bool:
    shop = primary_shop(book(), channel)
    if channel == "site":
        from analitik_importa.shop_credentials import env_seller_keys_allowed
        from analitik_importa.tenant import current_tenant_id

        if shop:
            return True
        return env_seller_keys_allowed(current_tenant_id(), saas_mode=settings().saas_mode)
    s = channel_settings(channel)
    if channel_has_env_keys(s, channel):
        return True
    return bool(shop and shop.get("status") == "connected" and (shop.get("credentials") or {}))


def render_connection_status(channel: str) -> bool:
    """Badge + detail. Returns True if connected."""
    shop = primary_shop(book(), channel)
    connected = channel_is_connected(channel)
    detail = ""
    if shop:
        detail = str(shop.get("last_check_detail") or "")
        if shop.get("name"):
            detail = f"{shop['name']}" + (f" · {detail}" if detail else "")
    if connected:
        st.markdown(
            badge("● Подключён", "#10b981")
            + (f' <span class="hint">{detail}</span>' if detail else ""),
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            badge("● Не подключено", "#94a3b8")
            + ' <span class="hint">Введите API-ключи ниже — данные магазина появятся на этой странице.</span>',
            unsafe_allow_html=True,
        )
    return connected


def render_channel_keys_block(channel: str, *, form_key: str | None = None) -> None:
    """Instruction + fields + save into shops registry."""
    fields = CHANNEL_KEY_FIELDS.get(channel, [])
    guide = CHANNEL_KEY_GUIDES.get(channel) or {}
    form_key = form_key or f"channel_keys_{channel}"

    with st.container(border=True):
        st.markdown(f"#### {guide.get('headline') or 'API-ключи'}")
        if guide.get("what"):
            st.write(guide["what"])
        steps = guide.get("steps") or []
        if steps:
            st.markdown("**Как получить и куда вставить — по шагам:**")
            for i, step in enumerate(steps, 1):
                st.markdown(f"{i}. {step}")
        keys_url = guide.get("keys_url")
        if keys_url:
            st.link_button("Открыть страницу ключей у маркетплейса", keys_url, width="stretch")

        shop = primary_shop(book(), channel)
        existing = dict((shop or {}).get("credentials") or {})
        # Prefill from .env if registry empty
        if not any(str(existing.get(k) or "").strip() for k, _, _ in fields):
            s = settings()
            for key, _, _ in fields:
                val = getattr(s, key, "") or ""
                if val:
                    existing[key] = str(val)

        with st.form(form_key):
            if not fields:
                st.caption("Для этого канала внешние ключи не нужны.")
            else:
                st.caption("Ключи сохраняются в реестр магазинов (тот же, что «Регистрация магазинов»).")
                cols = st.columns(2)
                values: dict[str, str] = {}
                for i, (key, label, secret) in enumerate(fields):
                    with cols[i % 2]:
                        default = "" if secret else str(existing.get(key) or "")
                        if key == "ebay_marketplace_id" and not default:
                            default = "EBAY_US"
                        values[key] = st.text_input(
                            label,
                            value=default,
                            type="password" if secret else "default",
                            placeholder="оставьте пустым, чтобы не менять" if secret and existing.get(key) else "",
                            key=f"{form_key}_{key}",
                        )
            submitted = st.form_submit_button("Сохранить ключи", type="primary", width="stretch")
            if submitted:
                if not fields:
                    st.info("Нечего сохранять.")
                else:
                    merged = dict(values)
                    for key, _label, secret in fields:
                        if secret and not str(merged.get(key) or "").strip() and existing.get(key):
                            merged[key] = str(existing.get(key) or "")
                    try:
                        _sid, ok, detail = upsert_channel_credentials(book(), channel, merged)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        _snapshot.clear()
                        st.cache_data.clear()
                        if ok:
                            st.success(f"Сохранено · {detail}")
                        else:
                            st.warning(f"Сохранено, но проверка не прошла: {detail}")
                        st.rerun()
