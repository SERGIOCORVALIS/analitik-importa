from __future__ import annotations

from datetime import datetime

import streamlit as st

from analitik_importa.config import ROOT_DIR
from analitik_importa.ui import nav
from analitik_importa.ui.ads import page_ads
from analitik_importa.ui.analytics_pages import (
    page_analytics_ads,
    page_analytics_summary,
    page_deficit,
    page_niche_search,
    page_pnl_detail,
    page_product_analytics,
    page_sales_report,
    page_turnover,
    page_visit_sources,
)
from analitik_importa.ui.channel_landings import (
    page_channel_aliexpress_landing,
    page_channel_amazon_landing,
    page_channel_avito_landing,
    page_channel_ebay_landing,
    page_channel_mega_landing,
    page_channel_site_landing,
    page_channel_vk_landing,
    page_channel_ym_landing,
)
from analitik_importa.ui.channels import page_channels
from analitik_importa.ui.common import inject_css
from analitik_importa.ui.customers import page_customers
from analitik_importa.ui.delivery import page_delivery
from analitik_importa.ui.dialogs import page_dialogs
from analitik_importa.ui.finance import page_accounting, page_expenses
from analitik_importa.ui.account import page_account, page_privacy_policy, page_user_agreement
from analitik_importa.ui.billing_page import page_billing
from analitik_importa.ui.help_page import page_help
from analitik_importa.ui.home import page_home
from analitik_importa.ui.marketplaces import page_ozon, page_wb
from analitik_importa.ui.orders import page_fulfillments, page_orders, page_tasks
from analitik_importa.ui.products_extra import page_feeds, page_import_export, page_prices_stocks
from analitik_importa.ui.promotion import page_abandoned_carts, page_promotion
from analitik_importa.ui.research import page_analyze, page_autoscan, page_econ, page_history
from analitik_importa.ui.settings_insales import page_settings_hub
from analitik_importa.ui.shop_registry import page_shop_registry
from analitik_importa.ui.site_channel import (
    page_site_blog,
    page_site_counters,
    page_site_data,
    page_site_delivery_methods,
    page_site_design,
    page_site_domains,
    page_site_files,
    page_site_pages_docs,
    page_site_payment_methods,
)
from analitik_importa.ui.stock import page_catalog, page_inventory, page_moves, page_plan, page_purchases
from analitik_importa.ui.storefront import page_storefront

ASSETS_DIR = ROOT_DIR / "assets"
LOGO_PATH = next((p for p in (ASSETS_DIR / "logo.png",) if p.is_file()), None)
LOGO_WIDE_PATH = next((p for p in (ASSETS_DIR / "logo-horizontal.png",) if p.is_file()), None)
PAGE_ICON = next(
    (p for p in (ASSETS_DIR / "favicon-32.png", ASSETS_DIR / "favicon.ico", LOGO_PATH) if p and p.is_file()),
    None,
)

# Сайдбар всегда развёрнут: handoff с витрины приходит до session_state,
# иначе initial_sidebar_state=collapsed «обрезает» кабинет после регистрации.
st.set_page_config(
    page_title="Analitik Importa",
    page_icon=str(PAGE_ICON) if PAGE_ICON else "📦",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_css()

from analitik_importa.observability import setup_observability
from analitik_importa.runtime_guard import assert_runtime_ready

setup_observability()
assert_runtime_ready()

# Cookie / handoff с публичной витрины (:8501) → сессия кабинета (user_id).
from analitik_importa.ui.account import (
    current_user_id as _current_user_id,
    current_user_plan_active as _current_user_plan_active,
    enter_demo_mode as _enter_demo_mode,
    has_cabinet_access as _has_cabinet_access,
    is_demo_mode as _is_demo_mode,
    stop_for_expired_plan as _stop_for_expired_plan,
    try_consume_handoff,
    try_restore_cookie_session,
)

if st.query_params.get("demo") == "1":
    _enter_demo_mode()
    try:
        del st.query_params["demo"]
    except Exception:
        pass

if try_restore_cookie_session() or try_consume_handoff():
    st.session_state["ui_surface"] = "cabinet"

from analitik_importa.tenant import bind_tenant

bind_tenant(_current_user_id())

if LOGO_PATH is not None:
    st.logo(str(LOGO_WIDE_PATH or LOGO_PATH), size="large", icon_image=str(LOGO_PATH))


def p(key: str, fn, title: str, icon: str, default: bool = False) -> st.Page:
    return nav.register(key, st.Page(fn, title=title, icon=icon, url_path=key, default=default))


def page_niche_rating() -> None:
    """Подпункт «Рейтинг ниш» — тот же скан, фокус на блоке рейтинга."""
    st.session_state["autoscan_focus"] = "rating"
    page_autoscan()


# Каналы продаж: один пункт на бренд — лендинг ИЛИ рабочий кабинет (WB/Ozon), без дублей.
pages = {
    "": [p("home", page_home, "Главная", ":material/home:", default=True)],
    "Каналы продаж": [
        p("channels", page_channels, "Добавить канал", "➕"),
        p("shops", page_shop_registry, "Регистрация магазинов", ":material/add_business:"),
        p("channel_mega", page_channel_mega_landing, "Мегамаркет", "🟢"),
        p("channel_wb", page_wb, "Wildberries", "🟣"),
        p("channel_ozon", page_ozon, "OZON", "🔵"),
        p("channel_ym", page_channel_ym_landing, "Яндекс.Маркет", "🟡"),
        p("channel_aliexpress", page_channel_aliexpress_landing, "AliExpress", "🟧"),
        p("channel_vk", page_channel_vk_landing, "ВКонтакте", "💙"),
        p("channel_avito", page_channel_avito_landing, "Авито", "🟠"),
        p("channel_ebay", page_channel_ebay_landing, "eBay", "🏷️"),
        p("channel_amazon", page_channel_amazon_landing, "Amazon", "📦"),
    ],
    "Сайт": [
        p("channel_site", page_channel_site_landing, "Подключение", "🔌"),
        p("storefront", page_storefront, "Витрина", "🖥️"),
        p("site_design", page_site_design, "Дизайн", "🎨"),
        p("site_data", page_site_data, "Данные сайта", "ℹ️"),
        p("site_pages", page_site_pages_docs, "Страницы и документы", "📄"),
        p("site_blog", page_site_blog, "Блог и статьи", "✍️"),
        p("site_files", page_site_files, "Файлы", "📁"),
        p("site_domains", page_site_domains, "Домены", "🌐"),
        p("site_delivery_methods", page_site_delivery_methods, "Способы доставки", "🚚"),
        p("site_payment", page_site_payment_methods, "Способы оплаты", "💳"),
        p("site_counters", page_site_counters, "Счётчики и коды", "📊"),
    ],
    "Закупки из Китая": [
        p("autoscan", page_autoscan, "Поиск товаров", ":material/travel_explore:"),
        p("niche_rating", page_niche_rating, "Рейтинг ниш", ":material/leaderboard:"),
        p("plan", page_plan, "План закупок", ":material/shopping_cart_checkout:"),
        p("analyze", page_analyze, "Анализ ниши", ":material/query_stats:"),
        p("econ", page_econ, "Юнит-экономика", ":material/payments:"),
        p("history", page_history, "История отчётов", ":material/history:"),
        p("niche_search", page_niche_search, "Поиск ниши MPSTATS", ":material/search:"),
    ],
    "Операционка": [
        p("inventory", page_inventory, "Склад · остатки", ":material/warehouse:"),
        p("orders", page_orders, "Заказы", ":material/shopping_bag:"),
        p("fulfillments", page_fulfillments, "Отгрузки", ":material/local_shipping:"),
        p("tasks", page_tasks, "Задачи", ":material/task_alt:"),
        p("catalog", page_catalog, "Каталог товаров", ":material/inventory_2:"),
        p("import_export", page_import_export, "Импорт/Экспорт", ":material/import_export:"),
        p("prices_stocks", page_prices_stocks, "Цены и остатки", ":material/sell:"),
        p("feeds", page_feeds, "Товарные выгрузки", ":material/upload_file:"),
        p("purchases", page_purchases, "Закупки и поставки", ":material/flight:"),
        p("moves", page_moves, "Движение товара", ":material/swap_horiz:"),
        p("delivery", page_delivery, "Доставка", ":material/local_shipping:"),
    ],
    "Аналитика": [
        p("analytics_summary", page_analytics_summary, "Сводка", ":material/dashboard:"),
        p("product_analytics", page_product_analytics, "Товарная аналитика", ":material/table_chart:"),
        p("pnl_detail", page_pnl_detail, "Прибыль и убытки", ":material/account_balance:"),
        p("sales_report", page_sales_report, "Отчёт по продажам", ":material/trending_up:"),
        p("turnover", page_turnover, "Оборачиваемость", ":material/autorenew:"),
        p("analytics_ads", page_analytics_ads, "Реклама товаров", ":material/campaign:"),
        p("visit_sources", page_visit_sources, "Источники посещений", ":material/travel_explore:"),
        p("deficit", page_deficit, "Дефицит товаров", ":material/warning:"),
        p("expenses", page_expenses, "Мои расходы", ":material/receipt_long:"),
        p("accounting", page_accounting, "Бухгалтерия", ":material/calculate:"),
    ],
    "Продвижение": [
        p("promotion", page_promotion, "Каналы рекламы", ":material/rocket_launch:"),
        p("ads", page_ads, "Реклама Ozon", ":material/ads_click:"),
        p("abandoned", page_abandoned_carts, "Брошенные корзины", ":material/shopping_cart:"),
    ],
    "Клиенты": [p("customers", page_customers, "Все клиенты", ":material/group:")],
    "Диалоги": [p("dialogs", page_dialogs, "Сообщения и отзывы", ":material/forum:")],
    "Настройки": [
        p("settings", page_settings_hub, "Настройки", ":material/settings:"),
        p("account", page_account, "Аккаунт", ":material/person:"),
        p("billing", page_billing, "Оплата", ":material/credit_card:"),
        p("help", page_help, "Помощь и чат", ":material/support_agent:"),
        p("privacy", page_privacy_policy, "Политика конфиденциальности", ":material/policy:"),
        p("agreement", page_user_agreement, "Пользовательское соглашение", ":material/description:"),
    ],
}

# expanded=True — НЕ «View less» (он обрезает всё меню целиком).
# Сворачивание отдельных групп — кликом по заголовку секции (chevron).
current = st.navigation(pages, position="sidebar", expanded=True)

# Outside «Настройки» drop nested query/state so the next sidebar click opens the hub.
if getattr(current, "url_path", "") != "settings":
    st.session_state.settings_nav = {"view": "hub"}
    for _qk in ("sv", "sg", "sp"):
        if _qk in st.query_params:
            del st.query_params[_qk]

with st.sidebar:
    st.divider()
    from analitik_importa.ui.common import settings as _settings

    _s = _settings()

    st.markdown(f"**📦 {(_s.shop_name or 'Analitik Importa').strip()}**")
    _bits = [x for x in (_s.shop_org_name, _s.shop_city or _s.shop_region, _s.shop_phone) if x]
    st.caption(
        (" · ".join(_bits) + "  \n" if _bits else "")
        + f"{_s.vat_label()} · {_s.currency_symbol or '₽'}  \n"
        f"Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    )
    # Выход только в левом меню (верхний бар убран).
    if _has_cabinet_access():
        if st.button("Выйти", key="sidebar_logout", width="stretch"):
            from analitik_importa.ui.account import logout_to_landing

            logout_to_landing()

# Доступ в кабинет ТОЛЬКО после cookie/handoff/логина или явного демо.
# Гость на любом пункте меню (кроме публичных юр. страниц) → витрина :8501.
_path = getattr(current, "url_path", "") or "home"
_public_paths = {"privacy", "agreement"}
if not _has_cabinet_access() and _path not in _public_paths:
    from analitik_importa.ui.landing import redirect_guest_to_vitrine

    redirect_guest_to_vitrine(
        notice="Кабинет доступен после регистрации или входа на витрине."
    )

from analitik_importa.accounts import PAYWALL_ALLOWED_PATHS

if (
    _has_cabinet_access()
    and not _is_demo_mode()
    and _current_user_id() is not None
    and _path not in PAYWALL_ALLOWED_PATHS
    and not _current_user_plan_active()
):
    _stop_for_expired_plan()

# Верхний бар (Домой / Витрина / Помощь / Оплата / …) не рендерим — только левое меню.
current.run()
