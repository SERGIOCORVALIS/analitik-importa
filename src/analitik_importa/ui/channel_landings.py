"""Посадочные страницы каналов: описания, ссылки на кабинеты и документацию API."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from analitik_importa.clients.channel_cabinets import channel_snapshot
from analitik_importa.config import ROOT_DIR
from analitik_importa.ui import nav
from analitik_importa.ui.channel_brands import logo_data_uri, logo_path
from analitik_importa.ui.common import badge, book, page_hero, settings
from analitik_importa.ui.theme import TOKENS

ASSETS = ROOT_DIR / "assets" / "channels"

# Порядок на экране «Добавить канал».
ADD_CHANNEL_KEYS = (
    "mega",
    "wb",
    "ozon",
    "ym",
    "aliexpress",
    "vk",
    "avito",
    "ebay",
    "amazon",
)

CHANNEL_LANDINGS: dict[str, dict] = {
    "ozon": {
        "title": "Ozon",
        "emoji": "🔵",
        "image": "ozon.png",
        "art_bg": "#005bff",
        "blurb": "Продажи, остатки FBO/FBS, финансы и Performance API — единый кабинет для импорта из Китая.",
        "description": (
            "Ozon — основной маркетплейс для многих импортёров: широкий спрос, FBO/FBS и прозрачная "
            "юнит-экономика. В Analitik Importa подтягиваются остатки, заказы (отправления), финансы "
            "и при наличии Performance-ключей — реклама. Подключение занимает несколько минут: "
            "Client-Id и API-ключ Seller API с правами на товары, остатки и финансы."
        ),
        "need": [
            "Client-Id и API-ключ Seller API",
            "Права: товары, остатки, финансы (чтение)",
            "Опционально: Performance Client ID / Secret для рекламы",
        ],
        "steps": [
            "Войдите в seller.ozon.ru → Настройки → Seller API",
            "Создайте ключ, скопируйте Client-Id и API-ключ",
            "Нажмите «Подключить Ozon» ниже или зарегистрируйте магазин с этими ключами",
            "Проверьте статус — данные появятся на складе и в заказах",
        ],
        "keys_help": (
            "Ключи создаются только в кабинете продавца Ozon. Старый ключ нельзя восстановить — "
            "только выпустить новый. Не публикуйте ключ и не вставляйте его в публичные репозитории."
        ),
        "connect_target": "channel_ozon",
        "register_channel": "ozon",
        "cabinet_url": "https://seller.ozon.ru/",
        "register_url": "https://seller.ozon.ru/app/registration",
        "docs_url": "https://docs.ozon.ru/api/seller/",
        "keys_url": "https://seller.ozon.ru/app/settings/api-keys",
    },
    "wb": {
        "title": "Wildberries",
        "emoji": "🟣",
        "image": "wildberries.png",
        "art_bg": "#cb11ab",
        "blurb": "Карточки, заказы, остатки и отчёт о реализации — контроль маржи после закупки в Китае.",
        "description": (
            "Wildberries даёт огромный охват в РФ. После закупки из Китая важно видеть остатки на "
            "складах МП, заказы и экономику реализации. Подключение — один API-токен с категориями "
            "Контент, Статистика, Аналитика, Цены и скидки. Для аналитики достаточно режима «Только чтение»."
        ),
        "need": [
            "API-токен продавца Wildberries",
            "Категории: Контент, Статистика, Аналитика, Цены и скидки",
            "Рекомендуется режим «Только чтение»",
        ],
        "steps": [
            "Откройте seller.wildberries.ru → Настройки → Доступ к API",
            "Создайте токен с нужными категориями и скопируйте его",
            "Нажмите «Подключить Wildberries» или сохраните токен в «Регистрация магазинов»",
            "Откройте Wildberries в меню — заказы и остатки подтянутся в кабинет",
        ],
        "keys_help": (
            "Токен создаётся в разделе «Доступ к API». Храните его как пароль: при утечке сразу "
            "отзовите токен в кабинете WB и выпустите новый. Ключи сохраняйте в «Регистрация магазинов»."
        ),
        "connect_target": "channel_wb",
        "register_channel": "wb",
        "cabinet_url": "https://seller.wildberries.ru/",
        "register_url": "https://seller.wildberries.ru/about-portal/ru/how-to-become-a-seller",
        "docs_url": "https://dev.wildberries.ru/",
        "keys_url": "https://seller.wildberries.ru/supplier-settings/access-to-api",
    },
    "ym": {
        "title": "Яндекс.Маркет",
        "emoji": "🟡",
        "image": "ya_market.png",
        "art_bg": "#fc0",
        "blurb": "Partner API: Campaign ID и Api-Key для заказов, остатков и выручки по магазину.",
        "description": (
            "Яндекс.Маркет — канал с сильным поисковым трафиком и моделью FBS/DBS. Для Analitik Importa "
            "нужны Campaign ID магазина и Api-Key из кабинета партнёра. После подключения доступны "
            "остатки, заказы и оценка выручки на базе заказов Partner API."
        ),
        "need": [
            "Campaign ID магазина в partner.market.yandex.ru",
            "Api-Key с правами на чтение заказов и остатков",
            "Активный договор / кабинет продавца",
        ],
        "steps": [
            "Откройте partner.market.yandex.ru и выберите магазин",
            "Настройки → API / Api-Key — создайте ключ и скопируйте Campaign ID",
            "Откройте «Регистрация магазинов», канал Яндекс.Маркет — сохраните Campaign ID и Api-Key",
            "Проверьте статус подключения в карточке магазина",
        ],
        "keys_help": (
            "Api-Key выпускается в кабинете партнёра. Campaign ID виден в URL и в карточке магазина. "
            "Оба поля обязательны — сохраняйте их в «Регистрация магазинов», не в отдельном кабинете."
        ),
        "connect_target": "shops",
        "register_channel": "ym",
        "cabinet_url": "https://partner.market.yandex.ru/",
        "register_url": "https://partner.market.yandex.ru/",
        "docs_url": "https://yandex.ru/dev/market/partner-api/doc/ru/",
        "keys_url": "https://partner.market.yandex.ru/",
    },
    "mega": {
        "title": "Мегамаркет",
        "emoji": "🟢",
        "image": "megamarket.png",
        "art_bg": "#00a34d",
        "blurb": "Дополнительный канал сбыта: токен кабинета, фид ассортимента и контроль остатков.",
        "description": (
            "Мегамаркет (СберМегаМаркет) — дополнительная витрина после проверки ниши на WB/Ozon. "
            "В Analitik Importa канал подключается API-токеном мерчанта: регистрация магазина, "
            "сохранение токена и проверка статуса. Полный live-склад по Мегамаркету развивается поэтапно; "
            "ключи уже можно хранить в мульти-магазине и готовить ассортиментный фид."
        ),
        "need": [
            "Кабинет мерчанта на partner.megamarket.ru",
            "API-токен интеграции (раздел API / интеграция)",
            "Доступ к заказам и остаткам по договору",
        ],
        "steps": [
            "Зарегистрируйтесь или войдите в кабинет Мегамаркета",
            "Откройте раздел интеграции / API и скопируйте токен",
            "Откройте «Регистрация магазинов», канал Мегамаркет — вставьте API-токен",
            "Проверьте статус — токен сохранится у карточки магазина",
        ],
        "keys_help": (
            "Токен выдаётся в партнёрском кабинете Мегамаркета после подключения интеграции. "
            "Сохраняйте его в «Регистрация магазинов». Если пункта API нет — запросите доступ у менеджера."
        ),
        "connect_target": "shops",
        "register_channel": "mega",
        "cabinet_url": "https://partner.megamarket.ru/",
        "register_url": "https://partner.megamarket.ru/",
        "docs_url": "https://partner.megamarket.ru/",
        "keys_url": "https://partner.megamarket.ru/",
    },
    "avito": {
        "title": "Авито",
        "emoji": "🟠",
        "image": "avito.png",
        "art_bg": "#00aaff",
        "blurb": "Локальные продажи и объявления: OAuth Client ID / Secret приложения Avito.",
        "description": (
            "Авито закрывает локальный и DBS-спрос, который не всегда есть на маркетплейсах. "
            "Подключение через приложение на developers.avito.ru: Client ID и Client Secret "
            "(client_credentials). Объявления попадают в единый склад; заказы — при включённом "
            "order-management scope. Комиссия Avito учитывается в юнит-экономике."
        ),
        "need": [
            "Приложение на developers.avito.ru",
            "Client ID и Client Secret",
            "Grant type: client_credentials",
        ],
        "steps": [
            "Создайте приложение на developers.avito.ru",
            "Скопируйте Client ID и Secret",
            "Откройте «Регистрация магазинов», канал Авито — сохраните Client ID и Secret",
            "Выполните проверку токена — статус появится в регистрации",
        ],
        "keys_help": (
            "Ключи приложения живут в кабинете разработчика Avito. Для продавца обычно достаточно "
            "client_credentials. Сохраняйте их в «Регистрация магазинов»."
        ),
        "connect_target": "shops",
        "register_channel": "avito",
        "cabinet_url": "https://www.avito.ru/professionals",
        "register_url": "https://www.avito.ru/professionals",
        "docs_url": "https://developers.avito.ru/",
        "keys_url": "https://developers.avito.ru/",
    },
    "aliexpress": {
        "title": "AliExpress",
        "emoji": "🟧",
        "image": "aliexpress.png",
        "art_bg": "#ff4747",
        "blurb": "Кросс-бордер и закупка: карточка канала сейчас, полный Seller API — в следующих релизах.",
        "description": (
            "AliExpress — и источник закупки, и потенциальный канал продаж. Сейчас в Analitik Importa "
            "доступна карточка подключения: регистрация магазина, заметки по поставщику и связка с "
            "юнит-экономикой / автопоиском. Полный Seller Open Platform API (App Key / Secret) "
            "подключается поэтапно — заложите карточку заранее, чтобы не потерять контекст поставщика."
        ),
        "need": [
            "Кабинет продавца AliExpress / Alibaba",
            "Позже: App Key и App Secret Open Platform",
            "Сейчас: карточка магазина и контакты поставщика в заметке",
        ],
        "steps": [
            "Создайте или откройте кабинет на seller.aliexpress.com",
            "Зарегистрируйте магазин AliExpress в Analitik Importa (канал «Сайт» + пометка в названии/заметке)",
            "Укажите контакты поставщика и артикулы в заметке",
            "Считайте маржу в юнит-экономике до закупки партии",
        ],
        "keys_help": (
            "Ключи Open Platform создаются в кабинете разработчика Alibaba/AliExpress. "
            "Пока live Seller API не включён — достаточно карточки магазина и ручных заметок."
        ),
        "connect_target": "settings",
        "register_channel": "site",
        "cabinet_url": "https://seller.aliexpress.com/",
        "register_url": "https://seller.aliexpress.com/",
        "docs_url": "https://openservice.aliexpress.com/",
        "keys_url": "https://openservice.aliexpress.com/",
        "soon": True,
    },
    "vk": {
        "title": "ВКонтакте",
        "emoji": "💙",
        "image": "vk.png",
        "art_bg": "#0077ff",
        "blurb": "Реклама и витрина VK: ретаргет и каталоги на карточки МП или свой сайт.",
        "description": (
            "ВКонтакте усиливает спрос на уже выбранные ниши: ретаргет, look-alike и каталоги на "
            "карточки WB/Ozon или витрину сайта. В Analitik Importa канал ведёт в раздел «Продвижение»: "
            "шпаргалка по направлениям, UTM и связка с ДРР. Токен рекламного кабинета ads.vk.com "
            "будет добавлен в следующих релизах — уже сейчас можно выстроить воронку вручную."
        ),
        "need": [
            "Кабинет VK Реклама (ads.vk.com)",
            "Позже: токен рекламного кабинета",
            "Сейчас: раздел Продвижение + UTM на SKU",
        ],
        "steps": [
            "Зарегистрируйте рекламный кабинет на ads.vk.com",
            "Нажмите «Подключить ВКонтакте» — откроется Продвижение",
            "Свяжите кампании с SKU через UTM",
            "Смотрите ДРР и маржу в сводке и юнит-экономике",
        ],
        "keys_help": (
            "Токены VK Ads выдаются в кабинете рекламы / приложениях VK. "
            "Пока автоматический импорт статистики не включён — используйте UTM и ручной учёт расходов."
        ),
        "connect_target": "promotion",
        "register_channel": "site",
        "cabinet_url": "https://ads.vk.com/",
        "register_url": "https://ads.vk.com/",
        "docs_url": "https://ads.vk.com/help",
        "keys_url": "https://ads.vk.com/help",
        "soon": True,
    },
    "ebay": {
        "title": "eBay",
        "emoji": "🏷️",
        "image": "ebay.png",
        "art_bg": "#e53238",
        "blurb": "Глобальный ценовой коридор: Browse API для анализа ниши, не объём продаж в РФ.",
        "description": (
            "eBay в Analitik Importa — сигнал цены и конкуренции на глобальном рынке для решений "
            "«что везти из Китая». Это не кабинет продавца РФ и не оценка продаж на Wildberries. "
            "Нужны EBAY_CLIENT_ID и EBAY_CLIENT_SECRET (developer.ebay.com), Marketplace ID "
            "(по умолчанию EBAY_US). Ключи сохраняются в настройках аналитики магазина."
        ),
        "need": [
            "Аккаунт на developer.ebay.com",
            "EBAY_CLIENT_ID и EBAY_CLIENT_SECRET приложения",
            "Marketplace ID (обычно EBAY_US)",
        ],
        "steps": [
            "Зарегистрируйтесь на developer.ebay.com и создайте приложение (Browse API)",
            "Скопируйте Client ID (App ID) и Client Secret (Cert ID)",
            "Нажмите «Подключить eBay» — откроются настройки аналитики",
            "Сохраните ключи и проверьте поиск ниши / автопоиск",
        ],
        "keys_help": (
            "В eBay Developer: Application Keys → App ID (Client ID) и Cert ID (Client Secret). "
            "Для Browse API обычно достаточно Production keys. Это каталожный сигнал, не Seller API РФ."
        ),
        "connect_target": "settings",
        "register_channel": "site",
        "cabinet_url": "https://www.ebay.com/sellerhub",
        "register_url": "https://developer.ebay.com/",
        "docs_url": "https://developer.ebay.com/api-docs/buy/browse/overview.html",
        "keys_url": "https://developer.ebay.com/my/keys",
        "settings_hint": "analytics",
    },
    "amazon": {
        "title": "Amazon",
        "emoji": "📦",
        "image": "amazon.png",
        "art_bg": "#ff9900",
        "blurb": "Каталог, цена и рейтинг Creators API + сигнал спроса в автопоиске. Не замена продаж РФ.",
        "description": (
            "Amazon используется как внешний ориентир по цене, рейтингу и спросу при выборе ниши "
            "для импорта. Creators API (Associates) даёт каталог и атрибуты товара; автопоиск может "
            "дополнять публичный сигнал. Это не кабинет Amazon.ru seller и не объём продаж на Ozon. "
            "Нужны Credential ID / Secret и Partner Tag из Amazon Associates."
        ),
        "need": [
            "Аккаунт Amazon Associates с доступом к Creators API",
            "AMAZON_CREDENTIAL_ID и AMAZON_CREDENTIAL_SECRET",
            "Partner Tag (ассоциированный тег)",
        ],
        "steps": [
            "Войдите в Amazon Associates и оформите доступ к Product Advertising / Creators API",
            "Скопируйте Credential ID, Secret и Partner Tag",
            "Нажмите «Подключить Amazon» — сохраните ключи в настройках аналитики",
            "Запустите автопоиск или анализ ниши — Amazon появится как внешний сигнал",
        ],
        "keys_help": (
            "Ключи создаются в кабинете Associates → Tools → Product Advertising API / Creators API. "
            "Partner Tag обязателен для запросов. Не используйте эти ключи как Seller Central credentials."
        ),
        "connect_target": "settings",
        "register_channel": "site",
        "cabinet_url": "https://affiliate-program.amazon.com/",
        "register_url": "https://affiliate-program.amazon.com/",
        "docs_url": "https://webservices.amazon.com/paapi5/documentation/",
        "keys_url": "https://affiliate-program.amazon.com/",
        "settings_hint": "analytics",
    },
    "site": {
        "title": "Сайт",
        "emoji": "🖥️",
        "image": "site.png",
        "art_bg": "#2b2d33",
        "blurb": "Свой канал: витрина из каталога и заказ в один клик.",
        "description": (
            "Собственная витрина без тяжёлого CMS: товары из каталога Analitik Importa, тексты "
            "оплаты и доставки, заказ в один клик. API-ключи маркетплейсов не обязательны."
        ),
        "need": [
            "Товары в каталоге",
            "Тексты оплаты / доставки",
            "API МП не обязательны",
        ],
        "steps": [
            "Заполните каталог и себестоимость",
            "Нажмите «Подключить Сайт»",
            "Принимайте заказы во вкладке витрины",
        ],
        "keys_help": "Для сайта внешние API-ключи не нужны.",
        "connect_target": "storefront",
        "register_channel": "site",
        "cabinet_url": "",
        "register_url": "",
        "docs_url": "",
        "keys_url": "",
    },
}


def _img(name: str) -> Path | None:
    path = ASSETS / name
    return path if path.is_file() else None


def _connected_flag(key: str) -> bool:
    from analitik_importa.ui.channel_keys_form import channel_is_connected

    if key in CHANNEL_LANDINGS and key != "site":
        try:
            return channel_is_connected(key)
        except Exception:
            pass
    s = settings()
    snap = channel_snapshot(s)
    if key in snap:
        return bool(snap[key])
    if key == "ebay":
        return bool(s.ebay_client_id and s.ebay_client_secret) and not s.use_api_stubs
    if key == "amazon":
        return bool(s.amazon_credential_id and s.amazon_credential_secret) and not s.use_api_stubs
    if key == "aliexpress":
        return any(x["channel"] == "aliexpress" for x in book().shops(active_only=True))
    if key == "vk":
        return any(x["channel"] == "vk" for x in book().shops(active_only=True))
    return False


def render_channel_cards() -> None:
    st.caption(
        "Все доступные каналы для добавления. Прокрутите страницу вниз — девять карточек с кнопкой "
        "«Подключить». Откроется инструкция, ссылки на кабинет и документацию по ключам."
    )
    for row_start in range(0, len(ADD_CHANNEL_KEYS), 3):
        chunk = ADD_CHANNEL_KEYS[row_start : row_start + 3]
        cols = st.columns(3)
        for i, key in enumerate(chunk):
            meta = CHANNEL_LANDINGS[key]
            ok = _connected_flag(key)
            uri = logo_data_uri(key)
            status = badge(
                "подключён" if ok else ("скоро" if meta.get("soon") else "не подключён"),
                TOKENS["success"] if ok else TOKENS["ink_soft"],
            )
            with cols[i]:
                logo_html = (
                    f'<img class="ch-card-logo" src="{uri}" alt="{meta["title"]}"/>'
                    if uri
                    else (
                        f'<div class="ch-card-logo" style="display:flex;align-items:center;'
                        f'justify-content:center;font-size:1.4rem">{meta["emoji"]}</div>'
                    )
                )
                st.markdown(
                    f'<div class="ch-card">'
                    f'<div class="ch-card-top">{logo_html}'
                    f'<div><p class="ch-card-title">{meta["title"]}</p>{status}</div></div>'
                    f'<div class="ch-card-body">{meta["blurb"]}</div></div>',
                    unsafe_allow_html=True,
                )
                label = "Открыть" if ok else "Подключить"
                if st.button(label, key=f"card_open_{key}", width="stretch", type="primary"):
                    st.switch_page(nav.page(f"channel_{key}"))


def _landing_page(key: str) -> None:
    """Единый экран канала: описание, ключи, статус, данные магазина."""
    from analitik_importa.ui.channel_page import render_channel_page

    if key == "site":
        # Сайт без API-ключей МП — краткая посадочная + переход на витрину
        meta = CHANNEL_LANDINGS[key]
        page_hero(meta["emoji"], meta["title"], meta["blurb"], logo_key=key)
        with st.container(border=True):
            st.markdown("#### О канале")
            st.write(meta.get("description") or meta["blurb"])
        if st.button("Открыть витрину", type="primary"):
            st.switch_page(nav.page("storefront"))
        return
    render_channel_page(key)


def page_channel_ozon_landing() -> None:
    _landing_page("ozon")


def page_channel_wb_landing() -> None:
    _landing_page("wb")


def page_channel_ym_landing() -> None:
    _landing_page("ym")


def page_channel_mega_landing() -> None:
    _landing_page("mega")


def page_channel_avito_landing() -> None:
    _landing_page("avito")


def page_channel_aliexpress_landing() -> None:
    _landing_page("aliexpress")


def page_channel_vk_landing() -> None:
    _landing_page("vk")


def page_channel_ebay_landing() -> None:
    _landing_page("ebay")


def page_channel_amazon_landing() -> None:
    _landing_page("amazon")


def page_channel_site_landing() -> None:
    _landing_page("site")
