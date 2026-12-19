"""InSales-class Settings hub and subsections (structure/fields adapted for Analitik Importa)."""

from __future__ import annotations

import html
from typing import Callable

import streamlit as st

from analitik_importa.accounting import TAX_MODES
from analitik_importa.env_store import ENV_PATH
from analitik_importa.storage import DB_PATH
from analitik_importa.ui import nav
from analitik_importa.ui.common import (
    cabinet_env_writes_allowed,
    page_hero,
    settings,
    useful_cards,
)


def save(values: dict[str, object]) -> None:
    from analitik_importa.ui.common import persist_cabinet_settings

    try:
        where = persist_cabinet_settings(values)
    except ValueError:
        return
    st.toast(f"Сохранено в {where}", icon="✅")


def _instruction(title: str, body: str, cards: list[tuple[str, str, str]] | None = None, *, expanded: bool = True) -> None:
    with st.expander("Инструкция к разделу", expanded=expanded):
        st.markdown(f"**{title}**\n\n{body}")
        if cards:
            useful_cards(cards)


def _crumb() -> None:
    """Back control for nested settings navigation (always on /settings)."""
    c1, _ = st.columns([1, 5])
    with c1:
        if st.button("← Назад", key="settings_nav_back"):
            nav_state = st.session_state.get("settings_nav", {"view": "hub"})
            group = nav_state.get("group")
            if nav_state.get("view") == "page" and group:
                _nav_set(view="group", group=group)
            else:
                _nav_set(view="hub")


def _footer() -> None:
    st.divider()
    if cabinet_env_writes_allowed():
        st.caption(f"Файл настроек: `{ENV_PATH}` · база: `{DB_PATH}`")
    else:
        st.caption(f"Параметры кабинета хранятся у аккаунта · база: `{DB_PATH}`")


# --------------------------------------------------------------------------- hub

# Nested navigation like InSales: hub → group → page (form).
# Keys match existing page_settings_* renderers.

SETTINGS_TREE: list[dict] = [
    {
        "id": "shop",
        "emoji": "⚙️",
        "title": "Настройки магазина",
        "blurb": "Карточка, налоги, валюты, склад и доступы.",
        "children": [
            ("account", "Карточка магазина", False),
            ("taxes", "Налоги", False),
            ("currencies", "Валюты", False),
            ("warehouses", "Мультисклад", False),
            ("contracts", "Договор", False),
            ("users", "Пользователи", False),
            ("ownership", "Смена владельца", False),
            ("request_logs", "История запросов", False),
            ("api_keys", "API-ключи магазинов", False),
        ],
    },
    {
        "id": "checkout",
        "emoji": "🛒",
        "title": "Оформление заказа",
        "blurb": "Оплата, доставка, статусы и правила витрины.",
        "children": [
            ("payment", "Способы оплаты", False),
            ("delivery", "Способы доставки", False),
            ("checkout", "Оформление заказа", False),
            ("custom_statuses", "Пользовательские статусы", False),
            ("quick_checkout", "Заказ в один клик", True),
            ("clients", "Клиенты", False),
        ],
    },
    {
        "id": "site",
        "emoji": "🖥️",
        "title": "Настройка сайта",
        "blurb": "Капча, письма, виджеты, SEO и подписка.",
        "children": [
            ("plan", "Аккаунт и подписка", False),
            ("mail_templates", "Шаблоны писем", True),
            ("redirects", "Редиректы", True),
            ("block_templates", "Шаблоны блоков", True),
            ("auth", "Авторизация", True),
            ("widgets", "Виджеты", False),
            ("site_notify", "Капча и уведомления", False),
            ("robots", "Robots.txt", False),
            ("seo", "SEO", False),
            ("snippets", "Системные сниппеты", False),
        ],
    },
    {
        "id": "products",
        "emoji": "🏷️",
        "title": "Настройки товаров",
        "blurb": "Параметры, типы цен, импорт и алерты.",
        "children": [
            ("product_params", "Параметры товаров", False),
            ("variant_props", "Свойства вариантов", False),
            ("extra_fields", "Дополнительные поля", False),
            ("category_groups", "Группы категорий", False),
            ("price_kinds", "Типы цен", False),
            ("options", "Опции", False),
            ("china", "Закупка из Китая", False),
            ("monitor", "Мониторинг Amazon / eBay", False),
            ("alerts", "Пороги алертов", False),
        ],
    },
]


_SETTINGS_QP = ("sv", "sg", "sp")


def _clear_settings_query() -> None:
    for key in _SETTINGS_QP:
        if key in st.query_params:
            del st.query_params[key]


def _write_settings_query(nav_state: dict) -> None:
    """Persist nested view in the URL so sidebar /settings (no params) always means hub."""
    view = str(nav_state.get("view") or "hub")
    if view == "hub":
        _clear_settings_query()
        return
    st.query_params["sv"] = view
    group = nav_state.get("group")
    if group:
        st.query_params["sg"] = str(group)
    elif "sg" in st.query_params:
        del st.query_params["sg"]
    page = nav_state.get("page")
    if page:
        st.query_params["sp"] = str(page)
    elif "sp" in st.query_params:
        del st.query_params["sp"]


def _nav_from_query() -> dict | None:
    """None → treat as hub (sidebar entry). Dict → nested view from internal navigation."""
    qp = st.query_params
    if "sv" not in qp:
        return None
    view = str(qp.get("sv") or "hub")
    if view == "hub":
        return {"view": "hub"}
    nav_state: dict = {"view": view}
    if "sg" in qp:
        nav_state["group"] = str(qp["sg"])
    if "sp" in qp:
        nav_state["page"] = str(qp["sp"])
    return nav_state


def _nav_get() -> dict:
    nav_state = st.session_state.get("settings_nav")
    if not isinstance(nav_state, dict) or "view" not in nav_state:
        nav_state = {"view": "hub"}
        st.session_state.settings_nav = nav_state
    return nav_state


def _nav_set(**kwargs: object) -> None:
    nav_state = dict(kwargs)
    st.session_state.settings_nav = nav_state
    _write_settings_query(nav_state)
    st.rerun()


def _sync_hub_from_sidebar() -> None:
    """«Настройки» in the left menu is /settings without sv → always the cards hub."""
    from_url = _nav_from_query()
    if from_url is None:
        st.session_state.settings_nav = {"view": "hub"}
        return
    st.session_state.settings_nav = from_url


def _group_by_id(group_id: str) -> dict | None:
    for g in SETTINGS_TREE:
        if g["id"] == group_id:
            return g
    return None


def _parent_of_page(page_id: str) -> str | None:
    for g in SETTINGS_TREE:
        for cid, _label, _muted in g["children"]:
            if cid == page_id:
                return g["id"]
    return None


def _render_group_card(group: dict) -> None:
    st.markdown(
        f'<div class="settings-card settings-card-hub">'
        f'<div class="head"><span class="ico">{group["emoji"]}</span>'
        f'{html.escape(group["title"])}</div>'
        f'<div class="blurb">{html.escape(group["blurb"])}</div></div>',
        unsafe_allow_html=True,
    )
    if st.button(
        group["title"],
        key=f"open_group_{group['id']}",
        use_container_width=True,
        type="secondary",
    ):
        _nav_set(view="group", group=group["id"])
    for cid, label, muted in group["children"]:
        btn_label = f"· {label}" if muted else label
        if st.button(
            btn_label,
            key=f"hub_page_{group['id']}_{cid}",
            use_container_width=True,
        ):
            _nav_set(view="page", group=group["id"], page=cid)


def _render_hub_index() -> None:
    """InSales hub: equal-width columns (empty slots keep placeholders so leftovers don't stretch)."""
    cols_per_row = 4
    for i in range(0, len(SETTINGS_TREE), cols_per_row):
        chunk = SETTINGS_TREE[i : i + cols_per_row]
        cols = st.columns(cols_per_row, gap="medium")
        for idx, col in enumerate(cols):
            with col:
                # Marker enables CSS equal 25% widths for this horizontal block.
                st.markdown(
                    '<span class="settings-hub-marker" aria-hidden="true"></span>',
                    unsafe_allow_html=True,
                )
                if idx < len(chunk):
                    _render_group_card(chunk[idx])
                else:
                    st.markdown(
                        '<div class="settings-hub-spacer" aria-hidden="true">&nbsp;</div>',
                        unsafe_allow_html=True,
                    )


def _render_group(group_id: str) -> None:
    group = _group_by_id(group_id)
    if not group:
        _nav_set(view="hub")
        return
    if st.button("← Все настройки", key="back_to_hub"):
        _nav_set(view="hub")
    page_hero(group["emoji"], group["title"], group["blurb"])
    st.caption("Нажмите подпункт — откроется отдельный экран только с его полями.")
    for cid, label, muted in group["children"]:
        btn_label = f"· {label}" if muted else label
        if st.button(
            btn_label,
            key=f"open_page_{group_id}_{cid}",
            use_container_width=True,
        ):
            _nav_set(view="page", group=group_id, page=cid)


def _render_site_notify() -> None:
    s = settings()
    _crumb()
    page_hero("🔔", "Капча и уведомления", "Защита форм и email для служебных писем.")
    with st.form("set_site_notify"):
        captcha = st.selectbox(
            "Тип капчи",
            ["yandex", "google"],
            index=0 if s.shop_captcha != "google" else 1,
            format_func=lambda x: "Yandex SmartCaptcha" if x == "yandex" else "Google reCAPTCHA",
        )
        sender = st.text_input("Имя отправителя Email", value=s.shop_sender_name)
        notify = st.text_input("Email для уведомлений", value=s.shop_notify_email)
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "SHOP_CAPTCHA": captcha,
                    "SHOP_SENDER_NAME": sender.strip(),
                    "SHOP_NOTIFY_EMAIL": notify.strip(),
                }
            )
    _footer()


def _page_renderer(page_id: str):
    mapping = {
        "account": page_settings_account,
        "taxes": page_settings_taxes,
        "currencies": page_settings_currencies,
        "warehouses": page_settings_warehouses,
        "contracts": page_settings_contracts,
        "users": page_settings_users,
        "ownership": page_settings_ownership,
        "request_logs": page_settings_request_logs,
        "api_keys": page_settings_api_keys,
        "payment": page_settings_payment,
        "delivery": page_settings_delivery,
        "checkout": page_settings_checkout,
        "custom_statuses": page_settings_custom_statuses,
        "quick_checkout": page_settings_quick_checkout,
        "clients": page_settings_clients,
        "plan": page_settings_plan,
        "mail_templates": page_settings_mail_templates,
        "redirects": page_settings_redirects,
        "block_templates": page_settings_block_templates,
        "auth": page_settings_auth,
        "widgets": page_settings_widgets,
        "site_notify": _render_site_notify,
        "robots": page_settings_robots,
        "seo": page_settings_seo,
        "snippets": page_settings_snippets,
        "product_params": page_settings_product_params,
        "variant_props": page_settings_variant_props,
        "extra_fields": page_settings_extra_fields,
        "category_groups": page_settings_category_groups,
        "price_kinds": page_settings_price_kinds,
        "options": page_settings_options,
        "china": page_settings_china,
        "monitor": page_settings_monitor,
        "alerts": page_settings_alerts,
    }
    return mapping.get(page_id)


def page_settings_hub() -> None:
    """InSales nested settings: hub → group → single page form."""
    _sync_hub_from_sidebar()
    nav_state = _nav_get()
    view = nav_state.get("view", "hub")

    if view == "page":
        page_id = str(nav_state.get("page") or "")
        # ensure group is known for back navigation
        if not nav_state.get("group"):
            parent = _parent_of_page(page_id)
            if parent:
                fixed = {"view": "page", "group": parent, "page": page_id}
                st.session_state.settings_nav = fixed
                _write_settings_query(fixed)
                nav_state = fixed
        renderer = _page_renderer(page_id)
        if renderer is None:
            st.warning("Раздел не найден.")
            if st.button("← К настройкам"):
                _nav_set(view="hub")
            return
        renderer()
        return

    if view == "group":
        _render_group(str(nav_state.get("group") or ""))
        return

    # hub
    s = settings()
    page_hero(
        "⚙️",
        "Настройки",
        "С этой страницы можно перейти к настройкам каждого раздела панели администратора.",
    )
    persist = (
        "сохранение в `.env`"
        if cabinet_env_writes_allowed()
        else "параметры аккаунта в базе, ключи магазинов — в реестре"
    )
    st.caption(
        f"{s.shop_name or 'Магазин'} · {s.vat_label()} · курс ¥→₽ {s.effective_cny_rub_rate():.4g} · "
        f"алерт остатков ≤ {s.alert_stock_days} дн. · {persist}"
    )
    st.caption("Каждый подпункт кликабелен: откроется отдельный экран только с его полями. «← Назад» вернёт к списку.")
    _render_hub_index()



# Keep old entry point name used by dashboard historically.
def page_my_store() -> None:
    page_settings_hub()


# --------------------------------------------------------------------------- subsections


def page_settings_account() -> None:
    s = settings()
    _crumb()
    page_hero("🏪", "Карточка магазина", "Контакты, регион и правила учёта остатков на витрине.")
    _instruction(
        "Для чего этот раздел",
        """
**Настройки магазина** задают имя и контакты (сайдбар, главная, витрина) и поведение склада:
скрытие нулевых остатков, запрет заказа сверх наличия, автосписание при заказе сайта.
Все галочки сохраняются в `.env` и сразу используются кодом витрины и остатков.
        """,
        [
            ("🏪", "Бренд", "Название и контакты видны в меню и на главной."),
            ("📦", "Склад", "Галочки влияют на витрину и списание остатков."),
        ],
    )
    with st.form("set_account"):
        st.markdown("##### Основные данные")
        name = st.text_input("Название", value=s.shop_name, placeholder="Например: MyShop — импорт из Китая")
        st.caption("Показывается в сайдбаре и заголовке главной.")
        phone = st.text_input("Телефон на сайте", value=s.shop_phone, placeholder="+7…")
        email = st.text_input("Email магазина", value=s.shop_email)
        sender = st.text_input("Имя отправителя для Email", value=s.shop_sender_name)
        captcha = st.selectbox(
            "Тип капчи",
            ["yandex", "google"],
            index=0 if s.shop_captcha != "google" else 1,
            format_func=lambda x: "Yandex SmartCaptcha" if x == "yandex" else "Google reCAPTCHA",
        )
        st.markdown("##### Данные владельца")
        notify = st.text_input("Email для уведомлений", value=s.shop_notify_email)
        fbs_notify = st.checkbox("Отправлять уведомления о FBS заказах на маркетплейсах", value=s.shop_fbs_notify)
        st.caption("Флаг для будущих писем; адрес уведомлений хранится в настройках.")
        org = st.text_input("Наименование организации или ИП", value=s.shop_org_name)
        c1, c2, c3 = st.columns(3)
        country = c1.text_input("Страна", value=s.shop_country)
        region = c2.text_input("Регион", value=s.shop_region)
        city = c3.text_input("Город/Район", value=s.shop_city)
        tz = st.text_input("Временная зона", value=s.shop_timezone)
        next_ord = st.number_input("Номер следующего заказа", min_value=1, value=int(s.shop_next_order))
        st.caption("Увеличивается при заказе с витрины.")
        st.markdown("##### Учёт и резервирование (галочки)")
        reserve = st.selectbox(
            "Резервировать товар при",
            ["create", "agree", "ship"],
            index=["create", "agree", "ship"].index(s.shop_reserve_on)
            if s.shop_reserve_on in ("create", "agree", "ship")
            else 0,
            format_func=lambda x: {"create": "создании заказа", "agree": "оплате / согласовании", "ship": "отгрузке"}[x],
        )
        st.caption("Когда списывать остаток на витрине (движение writeoff).")
        hide_zero = st.checkbox("Не показывать товар, если у него нулевой остаток", value=s.shop_hide_zero_stock)
        st.caption("Скрывает SKU с physical=0 в «Остатках» и на витрине.")
        move_zero = st.checkbox(
            "Перемещать товар в конец списка, если его нет на складе", value=s.shop_move_zero_end
        )
        st.caption("Сортирует витрину и остатки: сначала позиции с наличием.")
        auto_stock = st.checkbox("Автоматически учитывать остатки", value=s.shop_auto_stock)
        st.caption("Включает списание склада при заказе сайта.")
        forbid = st.checkbox("Запретить заказывать больше, чем есть в наличии", value=s.shop_forbid_overorder)
        st.caption("Блокирует заказ на витрине, если qty > own.")
        allow_short = st.checkbox(
            "Разрешить резервировать при недостаточном наличии", value=s.shop_allow_reserve_short
        )
        st.caption("Если выключено вместе с запретом — строгий контроль остатка.")
        line_comments = st.checkbox("Включить комментарии к позициям заказа", value=s.shop_order_line_comments)
        st.caption("Поле «Комментарий» в форме заказа на витрине.")
        phone_src = st.checkbox("Определение источника заказа по телефону", value=s.shop_phone_source)
        st.caption("Сохраняется для аналитики источников (флаг в настройках).")
        kit_real = st.checkbox("Рассчитывать реальные остатки комплектов", value=s.shop_kit_real_stock)
        kit_sum = st.checkbox(
            "Расчет остатков комплектов делать по сумме со всех складов", value=s.shop_kit_sum_warehouses
        )
        st.caption("Флаги комплектов — для будущей сборки kit-SKU.")
        zero_paid = st.checkbox(
            "Переводить заказ в статус оплачен при стоимости заказа равной нулю", value=s.shop_zero_paid
        )
        st.caption("Нулевые заказы сайта сразу получают статус paid.")
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "SHOP_NAME": name.strip(),
                    "SHOP_PHONE": phone.strip(),
                    "SHOP_EMAIL": email.strip(),
                    "SHOP_SENDER_NAME": sender.strip(),
                    "SHOP_CAPTCHA": captcha,
                    "SHOP_NOTIFY_EMAIL": notify.strip(),
                    "SHOP_FBS_NOTIFY": fbs_notify,
                    "SHOP_ORG_NAME": org.strip(),
                    "SHOP_COUNTRY": country.strip(),
                    "SHOP_REGION": region.strip(),
                    "SHOP_CITY": city.strip(),
                    "SHOP_TIMEZONE": tz.strip(),
                    "SHOP_NEXT_ORDER": int(next_ord),
                    "SHOP_RESERVE_ON": reserve,
                    "SHOP_HIDE_ZERO_STOCK": hide_zero,
                    "SHOP_MOVE_ZERO_END": move_zero,
                    "SHOP_AUTO_STOCK": auto_stock,
                    "SHOP_FORBID_OVERORDER": forbid,
                    "SHOP_ALLOW_RESERVE_SHORT": allow_short,
                    "SHOP_ORDER_LINE_COMMENTS": line_comments,
                    "SHOP_PHONE_SOURCE": phone_src,
                    "SHOP_KIT_REAL_STOCK": kit_real,
                    "SHOP_KIT_SUM_WAREHOUSES": kit_sum,
                    "SHOP_ZERO_PAID": zero_paid,
                }
            )
    st.page_link(nav.page("settings"), label="Все настройки")
    st.page_link(nav.page("shops"), label="Регистрация магазинов")
    _footer()


def page_settings_taxes() -> None:
    s = settings()
    _crumb()
    page_hero("🧾", "Налоги", "Ставка НДС по умолчанию и система налогообложения для управленческого учёта.")
    _instruction(
        "Для чего этот раздел",
        """
Здесь настраивается **ставка НДС по умолчанию** (визуальное отображение в товарах
и заказах — цены не пересчитываются автоматически) и режим налога для раздела
«Бухгалтерия» (УСН / НПД / ОСНО).

Доступные ставки НДС зависят от страны в «Карточке магазина».
        """,
        [
            ("🧾", "НДС", "Ставка по умолчанию для карточек и печатных форм."),
            ("📊", "УСН / НПД", "Оценка налога в управленческом П&У, не замена декларации."),
        ],
    )
    with st.form("set_taxes"):
        st.markdown("##### Настройка НДС")
        vat_opts = ["none", "0", "10", "20"]
        vat = st.selectbox(
            "Ставка НДС по умолчанию",
            vat_opts,
            index=vat_opts.index(s.vat_default) if s.vat_default in vat_opts else 0,
            format_func=lambda x: {
                "none": "Без НДС",
                "0": "0%",
                "10": "10%",
                "20": "20%",
            }[x],
        )
        st.caption("Подробнее: ставка влияет на отображение НДС; цены товаров сами не пересчитываются.")
        excise = st.checkbox(
            "Задавать предмет расчета",
            value=s.vat_excise_subject,
            help="Нужно для акцизных товаров при печати чеков.",
        )
        st.caption(
            "Если не установлено, позиции пробиваются как неакцизный товар."
        )
        skip_del = st.checkbox(
            "Не учитывать НДС для доставки",
            value=s.vat_skip_delivery,
            help="НДС для доставки будет отсутствовать в печатных формах.",
        )
        st.markdown("##### Система налогообложения (управленческий учёт)")
        modes = list(TAX_MODES)
        mode = st.selectbox(
            "Режим",
            modes,
            index=modes.index(s.tax_mode) if s.tax_mode in modes else 0,
            format_func=TAX_MODES.get,
        )
        rate = st.number_input("Ставка налога, %", min_value=0.0, max_value=50.0, value=float(s.tax_rate_pct), step=0.5)
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "VAT_DEFAULT": vat,
                    "VAT_EXCISE_SUBJECT": excise,
                    "VAT_SKIP_DELIVERY": skip_del,
                    "TAX_MODE": mode,
                    "TAX_RATE_PCT": rate,
                }
            )
    st.page_link(nav.page("accounting"), label="Открыть «Бухгалтерию»")
    _footer()


def page_settings_currencies() -> None:
    s = settings()
    _crumb()
    page_hero("💱", "Валюты", "Валюты витрины и склада — в том числе курс ¥→₽ для закупок из Китая.")
    _instruction(
        "Для чего этот раздел",
        """
**Валюты на сайте** — как показывать цены покупателю (символ, копейки, разряды).

**Валюты на складе** — если закупки в иностранной валюте (для импорта из Китая —
юань и курс обмена / наценка). Курс ЦБ можно включить как ориентир; для расчёта
себестоимости используется сохранённый курс ¥→₽.
        """,
    )
    with st.form("set_currencies"):
        st.markdown("##### Настройка валют на сайте")
        c1, c2, c3 = st.columns(3)
        site_cur = c1.selectbox(
            "Валюта на сайте",
            ["RUB", "USD", "EUR", "CNY"],
            index=["RUB", "USD", "EUR", "CNY"].index(s.currency_site)
            if s.currency_site in ("RUB", "USD", "EUR", "CNY")
            else 0,
        )
        symbol = c2.text_input("Символ валюты", value=s.currency_symbol)
        hide_kop = c3.checkbox("Не отображать копейки", value=s.currency_hide_kopecks)
        split = st.checkbox("Разделять разряды цены", value=s.currency_split_thousands)
        round_disc = st.checkbox("Округлять скидки", value=s.currency_round_discounts)
        st.markdown("##### Настройка валют на складе")
        c1, c2 = st.columns(2)
        wh_cur = c1.selectbox(
            "Валюта склада",
            ["RUB", "CNY", "USD", "EUR"],
            index=["RUB", "CNY", "USD", "EUR"].index(s.currency_warehouse)
            if s.currency_warehouse in ("RUB", "CNY", "USD", "EUR")
            else 0,
        )
        use_cbr = c2.checkbox("Использовать курс ЦБ", value=s.currency_use_cbr)
        rate = st.number_input(
            "Курс обмена ¥ → ₽ (склад / импорт)",
            min_value=0.1,
            value=float(s.cny_rub_rate),
            step=0.1,
            help="Базовый курс. Итоговый с наценкой используется в юнит-экономике и автопоиске.",
        )
        markup = st.number_input("Наценка к курсу обмена, %", min_value=0.0, value=float(s.currency_markup_pct), step=0.5)
        eff = float(rate) * (1.0 + float(markup) / 100.0)
        st.caption(f"Эффективный курс с наценкой: **{eff:.4g}** ₽/¥ — так считаются закупки и ниши.")
        round_whole = st.checkbox("Округлять до целого числа", value=s.currency_round_whole)
        from analitik_importa.config import Settings as _S

        preview = _S.model_construct(
            currency_symbol=symbol or "₽",
            currency_hide_kopecks=hide_kop,
            currency_split_thousands=split,
            currency_round_whole=round_whole,
        )
        st.caption(f"Превью формата цены: {preview.format_money(12345.67)}")
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "CURRENCY_SITE": site_cur,
                    "CURRENCY_SYMBOL": symbol.strip() or "₽",
                    "CURRENCY_HIDE_KOPECKS": hide_kop,
                    "CURRENCY_SPLIT_THOUSANDS": split,
                    "CURRENCY_ROUND_DISCOUNTS": round_disc,
                    "CURRENCY_WAREHOUSE": wh_cur,
                    "CURRENCY_USE_CBR": use_cbr,
                    "CNY_RUB_RATE": rate,
                    "CURRENCY_MARKUP_PCT": markup,
                    "CURRENCY_ROUND_WHOLE": round_whole,
                }
            )
    st.info(
        f"Сейчас в расчётах: эффективный курс {s.effective_cny_rub_rate():.4g} ₽/¥ · "
        f"формат {s.format_money(1999)} · склад {s.currency_warehouse}."
    )
    st.page_link(nav.page("econ"), label="Юнит-экономика (проверка курса)")
    _footer()


def page_settings_warehouses() -> None:
    s = settings()
    _crumb()
    page_hero("🏭", "Мультисклад", "Свой склад + остатки FBO/FBS маркетплейсов в одной модели учёта.")
    _instruction(
        "Для чего этот раздел",
        """
Мультисклад объединяет ваш склад и склады площадок. Здесь задаются сроки
поставки из Китая и параметры покрытия — они используются в «Остатках»
и «Отгрузках».
        """,
    )
    with st.form("set_wh"):
        c1, c2, c3, c4 = st.columns(4)
        lead = c1.number_input("Срок из Китая, дн.", min_value=1, value=s.lead_time_days)
        safety = c2.number_input("Страховой запас, дн.", min_value=0, value=s.safety_days)
        cover = c3.number_input("Покрытие после прихода, дн.", min_value=1, value=s.cover_days)
        window = c4.number_input("Окно продаж, дн.", min_value=7, max_value=90, value=s.sales_window_days)
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "LEAD_TIME_DAYS": lead,
                    "SAFETY_DAYS": safety,
                    "COVER_DAYS": cover,
                    "SALES_WINDOW_DAYS": window,
                }
            )
    c1, c2 = st.columns(2)
    c1.page_link(nav.page("inventory"), label="Остатки")
    c2.page_link(nav.page("prices_stocks"), label="Цены и остатки")
    _footer()


def _simple_page(
    title: str,
    emoji: str,
    subtitle: str,
    body: str,
    *,
    links: list[tuple[str, str]] | None = None,
    form: Callable[[], None] | None = None,
) -> None:
    _crumb()
    page_hero(emoji, title, subtitle)
    _instruction("Для чего этот раздел", body)
    if form:
        form()
    if links:
        cols = st.columns(min(3, len(links)))
        for col, (label, key) in zip(cols, links):
            col.page_link(nav.page(key), label=label)
    _footer()


def page_settings_contracts() -> None:
    _simple_page(
        "Договор",
        "📄",
        "Реквизиты и договоры с контрагентами / оферта магазина.",
        "Храните юридические тексты и реквизиты. Страницы оферты и оплаты — в канале «Сайт».",
        links=[("Страницы и документы", "site_pages"), ("Оплата на сайте", "site_payment")],
    )


def page_settings_users() -> None:
    _simple_page(
        "Пользователи",
        "👥",
        "Доступ сотрудников к кабинету.",
        "Мультипользовательский доступ — в следующих релизах. Сейчас кабинет однопользовательский "
        "(локальный `.env` и база на этом компьютере).",
    )


def page_settings_ownership() -> None:
    _simple_page(
        "Смена владельца",
        "🔁",
        "Передача аккаунта другому владельцу.",
        "В локальной установке Analitik Importa владелец — пользователь этой машины. "
        "Для передачи достаточно скопировать `.env` и `data/analitik.db` новому оператору.",
    )


def page_settings_request_logs() -> None:
    _simple_page(
        "История запросов",
        "📜",
        "Журнал обращений к API и сформированных отчётов.",
        "Смотрите историю аналитических отчётов и проверок подключений.",
        links=[("История отчётов", "history"), ("Регистрация магазинов", "shops")],
    )


def page_settings_payment() -> None:
    _simple_page(
        "Способы оплаты",
        "💳",
        "Способы оплаты для витрины и тексты для покупателя.",
        "Настройте описание оплаты на сайте. Эквайринг маркетплейсов живёт в их кабинетах.",
        links=[("Способы оплаты (сайт)", "site_payment"), ("Витрина", "storefront")],
    )


def page_settings_delivery() -> None:
    _simple_page(
        "Доставка",
        "🚚",
        "Схемы FBO / FBS / DBS и способы доставки.",
        "Опишите доставку для сайта и логику отгрузок на маркетплейсы.",
        links=[("Доставка", "delivery"), ("Способы доставки (сайт)", "site_delivery"), ("Отгрузки", "fulfillments")],
    )


def page_settings_checkout() -> None:
    _simple_page(
        "Оформление заказа",
        "🛒",
        "Поля и сценарий оформления заказа на витрине.",
        "Заказ с витрины сохраняется в единой ленте «Заказы». Расширенные поля чекаута — по мере развития сайта.",
        links=[("Витрина", "storefront"), ("Все заказы", "orders")],
    )


def page_settings_custom_statuses() -> None:
    from analitik_importa.storage import SITE_ORDER_STATUSES

    _crumb()
    page_hero("🏷️", "Пользовательские статусы", "Статусы заказов сайта и операционные статусы.")
    _instruction(
        "Для чего этот раздел",
        "Список статусов заказов витрины. Статусы маркетплейсов приходят из их API.",
    )
    st.dataframe(
        [{"Код": k, "Название": v} for k, v in SITE_ORDER_STATUSES.items()],
        hide_index=True,
        width="stretch",
    )
    st.page_link(nav.page("orders"), label="Лента заказов")
    _footer()


def page_settings_quick_checkout() -> None:
    _simple_page(
        "Заказ в один клик",
        "⚡",
        "Быстрый заказ с минимумом полей.",
        "На витрине уже есть упрощённое оформление. Отдельный модуль «в один клик» — заготовка тарифа.",
        links=[("Витрина", "storefront")],
    )


def page_settings_clients() -> None:
    _simple_page(
        "Клиенты",
        "👤",
        "Типы клиентов и база покупателей.",
        "Клиенты собираются из заказов сайта. Сегменты и типы — в CRM-разделе.",
        links=[("Все клиенты", "customers")],
    )


def page_settings_plan() -> None:
    _crumb()
    page_hero("⭐", "Аккаунт и подписка", "Регистрация (152-ФЗ), тарифы и оплата.")
    _instruction(
        "Для чего этот раздел",
        """
Регистрация с обязательными согласиями, политика конфиденциальности, оплата тарифа.
Живой эквайер — ЮKassa при ключах в окружении. Без ключей тариф сам не активируется.
        """,
    )
    c1, c2, c3 = st.columns(3)
    c1.page_link(nav.page("account"), label="Аккаунт / регистрация")
    c2.page_link(nav.page("billing"), label="Оплата тарифа")
    c3.page_link(nav.page("privacy"), label="Политика конфиденциальности")
    _footer()


def page_settings_mail_templates() -> None:
    _simple_page(
        "Шаблоны писем",
        "✉️",
        "Письма о заказе, регистрации и уведомлениях.",
        "Шаблоны писем — заготовка. Сейчас уведомления настраиваются email-адресом в карточке магазина.",
        links=[("Все настройки", "settings")],
    )


def page_settings_redirects() -> None:
    _simple_page("Редиректы", "↪️", "Правила перенаправления URL.", "Заготовка раздела для SEO-редиректов витрины.")


def page_settings_block_templates() -> None:
    _simple_page(
        "Шаблоны блоков",
        "🧩",
        "Повторяемые блоки контента сайта.",
        "Контентные блоки сайта — в разделе «Сайт → Дизайн / Страницы».",
        links=[("Дизайн", "site_design"), ("Страницы", "site_pages")],
    )


def page_settings_auth() -> None:
    _simple_page(
        "Авторизация",
        "🔐",
        "Регистрация и вход покупателей.",
        "Авторизация покупателей витрины — в следующих релизах. Сейчас заказ доступен без личного кабинета.",
    )


def page_settings_widgets() -> None:
    _simple_page(
        "Виджеты",
        "🧱",
        "Виджеты и сниппеты на витрине.",
        "Счётчики и произвольные коды — в «Сайт → Счётчики и коды».",
        links=[("Счётчики и коды", "site_counters")],
    )


def page_settings_robots() -> None:
    _simple_page(
        "Robots.txt",
        "🤖",
        "Правила индексации для поисковых роботов.",
        "Редактируйте robots и SEO-параметры в канале «Сайт».",
        links=[("Витрина / SEO", "storefront"), ("Данные сайта", "site_data")],
    )


def page_settings_seo() -> None:
    _simple_page(
        "SEO",
        "🔎",
        "Шаблоны title/description и мета-теги.",
        "SEO-настройки витрины и страниц — в разделе «Сайт».",
        links=[("Витрина", "storefront"), ("Страницы и документы", "site_pages")],
    )


def page_settings_snippets() -> None:
    _simple_page(
        "Системные сниппеты",
        "💻",
        "Системные вставки кода для разработчиков.",
        "Заготовка для продвинутой кастомизации шаблона.",
        links=[("Счётчики и коды", "site_counters")],
    )


def page_settings_product_params() -> None:
    _simple_page(
        "Параметры товаров",
        "🏷️",
        "Характеристики и параметры карточек.",
        "Параметры и себестоимость ведутся в каталоге Analitik Importa.",
        links=[("Каталог товаров", "catalog"), ("Импорт/Экспорт", "import_export")],
    )


def page_settings_variant_props() -> None:
    _simple_page(
        "Свойства вариантов",
        "🎨",
        "Размер, цвет и другие свойства вариантов.",
        "Варианты SKU учитываются как отдельные артикулы в каталоге и на МП.",
        links=[("Каталог товаров", "catalog")],
    )


def page_settings_extra_fields() -> None:
    _simple_page(
        "Дополнительные поля",
        "➕",
        "Произвольные поля карточки товара.",
        "Заготовка раздела. Доп. поля можно вести через заметки и CSV-импорт.",
    )


def page_settings_category_groups() -> None:
    _simple_page(
        "Группы категорий",
        "📁",
        "Группировка категорий для скидок и навигации.",
        "Заготовка. Категории МП подтягиваются из кабинетов Ozon/WB.",
    )


def page_settings_price_kinds() -> None:
    s = settings()
    _crumb()
    page_hero("💰", "Типы цен", "Розничная цена, себестоимость и комиссии каналов.")
    _instruction(
        "Для чего этот раздел",
        "Задайте параметры юнит-экономики: комиссии МП, рекламу, брак и целевую маржу. "
        "Они используются в расчётах импорта и отчётах.",
    )
    with st.form("set_price_kinds"):
        c1, c2, c3, c4 = st.columns(4)
        c_wb = c1.number_input("Комиссия WB, %", min_value=0.0, value=float(s.commission_wb_pct), step=0.5)
        c_oz = c2.number_input("Комиссия Ozon, %", min_value=0.0, value=float(s.commission_ozon_pct), step=0.5)
        c_ym = c3.number_input("Комиссия ЯМ, %", min_value=0.0, value=float(s.commission_ym_pct), step=0.5)
        c_av = c4.number_input("Комиссия Avito, %", min_value=0.0, value=float(s.commission_avito_pct), step=0.5)
        c1, c2, c3 = st.columns(3)
        ads = c1.number_input("Реклама, %", min_value=0.0, value=float(s.ads_pct), step=0.5)
        defect = c2.number_input("Брак/возвраты, %", min_value=0.0, value=float(s.defect_pct), step=0.5)
        target = c3.number_input("Целевая маржа, %", min_value=1.0, value=float(s.target_margin_pct), step=1.0)
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "COMMISSION_WB_PCT": c_wb,
                    "COMMISSION_OZON_PCT": c_oz,
                    "COMMISSION_YM_PCT": c_ym,
                    "COMMISSION_AVITO_PCT": c_av,
                    "ADS_PCT": ads,
                    "DEFECT_PCT": defect,
                    "TARGET_MARGIN_PCT": target,
                }
            )
    st.page_link(nav.page("prices_stocks"), label="Цены и остатки")
    _footer()


def page_settings_options() -> None:
    _simple_page(
        "Опции",
        "🧰",
        "Сопутствующие опции и аксессуары к товару.",
        "Заготовка раздела. Связки товаров можно вести вручную в каталоге.",
        links=[("Каталог товаров", "catalog")],
    )


def page_settings_china() -> None:
    s = settings()
    _crumb()
    page_hero("🇨🇳", "Закупка из Китая", "Сроки поставки, карго и курс для юнит-экономики импорта.")
    _instruction(
        "Для чего этот раздел",
        "Параметры карго и сроков используются в плане закупок, остатках и расчёте маржи. "
        "Курс ¥→₽ с наценкой — из «Валюты».",
    )
    with st.form("set_china"):
        c1, c2, c3, c4 = st.columns(4)
        lead = c1.number_input("Срок из Китая, дн.", min_value=1, value=s.lead_time_days)
        safety = c2.number_input("Страховой запас, дн.", min_value=0, value=s.safety_days)
        cover = c3.number_input("Покрытие после прихода, дн.", min_value=1, value=s.cover_days)
        weight = c4.number_input("Вес по умолчанию, кг", min_value=0.01, value=float(s.default_weight_kg), step=0.05)
        cargo = st.number_input("Карго, ₽/кг", min_value=0.0, value=float(s.cargo_per_kg_rub), step=10.0)
        include_cargo = st.checkbox("Учитывать карго в экономике по умолчанию", value=s.china_include_cargo)
        st.caption("Если выключено — юнит-экономика подставляет 0 ₽/кг, сам тариф карго сохраняется.")
        remind = st.checkbox("Напоминать о просроченных поставках на главной", value=s.china_lead_remind)
        st.caption("Включает блок «просрочен приход» на главной.")
        st.info(f"Эффективный курс сейчас: {s.effective_cny_rub_rate():.4g} ₽/¥ (смотрите «Валюты»).")
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "LEAD_TIME_DAYS": lead,
                    "SAFETY_DAYS": safety,
                    "COVER_DAYS": cover,
                    "DEFAULT_WEIGHT_KG": weight,
                    "CARGO_PER_KG_RUB": cargo,
                    "CHINA_INCLUDE_CARGO": include_cargo,
                    "CHINA_LEAD_REMIND": remind,
                }
            )
    st.page_link(nav.page("plan"), label="План закупок")
    st.page_link(nav.page("econ"), label="Юнит-экономика")
    _footer()


def page_settings_monitor() -> None:
    s = settings()
    _crumb()
    page_hero("📡", "Мониторинг Amazon / eBay", "Какие внешние источники включать в анализ ниши по умолчанию.")
    _instruction(
        "Для чего этот раздел",
        "Галочки задают значения по умолчанию на экране «Анализ ниши». "
        "Ключи Amazon/eBay/MPSTATS задаёт оператор платформы.",
    )
    with st.form("set_monitor"):
        amz = st.checkbox("Мониторить Amazon (Creators / публичный поиск)", value=s.monitor_amazon)
        st.caption("По умолчанию включать Amazon в анализе ниши.")
        ebay = st.checkbox("Мониторить eBay Browse API", value=s.monitor_ebay)
        st.caption("По умолчанию включать eBay в анализе ниши.")
        mp = st.checkbox("Мониторить MPSTATS (WB / Ozon)", value=s.monitor_mpstats)
        ym = st.checkbox("Мониторить Яндекс Маркет (публичный поиск)", value=s.monitor_yandex_market)
        payload: dict[str, object] = {
            "MONITOR_AMAZON": amz,
            "MONITOR_EBAY": ebay,
            "MONITOR_MPSTATS": mp,
            "MONITOR_YANDEX_MARKET": ym,
        }
        if cabinet_env_writes_allowed():
            stubs = st.checkbox("Тестовые stubs для eBay / MPSTATS / Amazon", value=s.use_api_stubs)
            st.caption("USE_API_STUBS — без реальных ключей API.")
            payload["USE_API_STUBS"] = stubs
        else:
            st.caption("Режим stubs и платформенные ключи меняет только оператор.")
        if st.form_submit_button("Сохранить", type="primary"):
            save(payload)
    st.page_link(nav.page("analyze"), label="Анализ ниши")
    st.page_link(nav.page("settings"), label="API-ключи · настройки")
    _footer()


def page_settings_alerts() -> None:
    s = settings()
    _crumb()
    page_hero("🚨", "Пороги алертов", "Когда главная и остатки считают ситуацию срочной.")
    _instruction(
        "Для чего этот раздел",
        "Пороги влияют на блок «Что сделать сегодня» на главной: мало дней покрытия, "
        "низкая маржа, сильное падение цены (для будущих сигналов ниши).",
    )
    with st.form("set_alerts"):
        stock_d = st.number_input(
            "Алерт по остатку: дней покрытия ≤",
            min_value=1,
            max_value=365,
            value=int(s.alert_stock_days),
            help="SKU с days_cover ниже порога попадут в срочные задачи на главной.",
        )
        margin = st.number_input(
            "Алерт по марже, % ≤",
            min_value=0.0,
            value=float(s.alert_margin_pct),
            step=0.5,
        )
        st.caption("Если целевая маржа в типах цен выше, а расчёт ниже порога — сигнал на главной.")
        drop = st.number_input(
            "Алерт падения цены ниши, % ≥",
            min_value=0.0,
            value=float(s.alert_price_drop_pct),
            step=0.5,
        )
        st.caption("Порог для сравнения цен в отчётах ниши / автопоиска.")
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "ALERT_STOCK_DAYS": int(stock_d),
                    "ALERT_MARGIN_PCT": margin,
                    "ALERT_PRICE_DROP_PCT": drop,
                }
            )
    st.page_link(nav.page("home"), label="Главная")
    st.page_link(nav.page("inventory"), label="Остатки")
    _footer()


def page_settings_api_keys() -> None:
    from analitik_importa.ui.common import cabinet_env_writes_allowed

    s = settings()
    _crumb()
    page_hero("🔑", "API-ключи магазинов", "Ozon, Wildberries, ЯМ, Мегамаркет, Авито и источники аналитики.")
    if not cabinet_env_writes_allowed():
        st.info(
            "Ключи Seller API хранятся в реестре магазинов вашего аккаунта. "
            "Общий `.env` кабинету арендатора недоступен."
        )
        st.page_link(nav.page("shops"), label="Регистрация магазинов (проверка ключей)")
        _footer()
        return
    _instruction(
        "Для чего этот раздел",
        "Ключи сохраняются в `.env` и используются лентой заказов, остатками, рекламой и анализом ниш.",
    )
    with st.form("set_api_keys"):
        st.markdown("##### Маркетплейсы РФ")
        c1, c2 = st.columns([1, 2])
        ozon_id = c1.text_input("Ozon Client-Id", value=s.ozon_client_id)
        ozon_key = c2.text_input("Ozon API-ключ", value=s.ozon_api_key, type="password")
        c1, c2 = st.columns([1, 2])
        perf_id = c1.text_input("Ozon Performance Client ID", value=s.ozon_perf_client_id)
        perf_secret = c2.text_input("Performance Secret", value=s.ozon_perf_client_secret, type="password")
        wb = st.text_input("Токен Wildberries", value=s.wb_api_token, type="password")
        c1, c2 = st.columns([1, 2])
        ym_id = c1.text_input("ЯМ Campaign ID", value=s.ym_campaign_id)
        ym_tok = c2.text_input("ЯМ Api-Key", value=s.ym_api_token, type="password")
        mega = st.text_input("Мегамаркет токен", value=s.megamarket_token, type="password")
        c1, c2 = st.columns(2)
        av_id = c1.text_input("Avito Client ID", value=s.avito_client_id)
        av_sec = c2.text_input("Avito Secret", value=s.avito_client_secret, type="password")
        st.markdown("##### Внешняя аналитика")
        mpstats = st.text_input("MPSTATS токен", value=s.mpstats_token, type="password")
        c1, c2 = st.columns(2)
        ebay_id = c1.text_input("eBay Client ID", value=s.ebay_client_id)
        ebay_sec = c2.text_input("eBay Secret", value=s.ebay_client_secret, type="password")
        c1, c2, c3 = st.columns(3)
        amz_id = c1.text_input("Amazon Credential ID", value=s.amazon_credential_id)
        amz_sec = c2.text_input("Amazon Secret", value=s.amazon_credential_secret, type="password")
        amz_tag = c3.text_input("Partner Tag", value=s.amazon_partner_tag)
        if st.form_submit_button("Сохранить ключи", type="primary"):
            save(
                {
                    "OZON_CLIENT_ID": ozon_id.strip(),
                    "OZON_API_KEY": ozon_key.strip(),
                    "OZON_PERF_CLIENT_ID": perf_id.strip(),
                    "OZON_PERF_CLIENT_SECRET": perf_secret.strip(),
                    "WB_API_TOKEN": wb.strip(),
                    "YM_CAMPAIGN_ID": ym_id.strip(),
                    "YM_API_TOKEN": ym_tok.strip(),
                    "MEGAMARKET_TOKEN": mega.strip(),
                    "AVITO_CLIENT_ID": av_id.strip(),
                    "AVITO_CLIENT_SECRET": av_sec.strip(),
                    "MPSTATS_TOKEN": mpstats.strip(),
                    "EBAY_CLIENT_ID": ebay_id.strip(),
                    "EBAY_CLIENT_SECRET": ebay_sec.strip(),
                    "AMAZON_CREDENTIAL_ID": amz_id.strip(),
                    "AMAZON_CREDENTIAL_SECRET": amz_sec.strip(),
                    "AMAZON_PARTNER_TAG": amz_tag.strip(),
                }
            )
    st.page_link(nav.page("shops"), label="Регистрация магазинов (проверка ключей)")
    _footer()
