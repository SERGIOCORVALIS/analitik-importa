"""«Мой магазин» — settings hub in InSales-like card layout, content for Analitik Importa."""

from __future__ import annotations

import streamlit as st

from analitik_importa.accounting import TAX_MODES
from analitik_importa.clients.channel_cabinets import all_extra_statuses, channel_snapshot
from analitik_importa.env_store import ENV_PATH
from analitik_importa.storage import DB_PATH
from analitik_importa.ui import nav
from analitik_importa.ui.common import (
    badge,
    cabinet_env_writes_allowed,
    page_hero,
    settings,
    settings_card,
    settings_card_grid,
)


SECTIONS = {
    "shop": "Настройки магазина",
    "register": "Регистрация магазинов",
    "checkout": "Оформление и доставка",
    "site": "Настройки сайта",
    "products": "Настройки товаров",
    "channels": "Каналы и кабинеты",
    "import": "Импорт из Китая",
    "tax": "Налоги",
    "analytics": "Источники аналитики",
}


def save(values: dict[str, object]) -> None:
    from analitik_importa.ui.common import persist_cabinet_settings

    try:
        where = persist_cabinet_settings(values)
    except ValueError:
        return
    st.toast(f"Сохранено в {where}", icon="✅")


def check(name: str, fn) -> None:
    try:
        with st.spinner(f"Проверяю {name}…"):
            info = fn()
        st.success(f"{name}: подключено — {info}")
    except Exception as exc:
        st.error(f"{name}: {exc}")


def _goto(section: str) -> None:
    st.session_state["my_store_section"] = section


def page_my_store() -> None:
    s = settings()
    page_hero(
        "🏪",
        "Мой магазин",
        "Кабинет настроек: каналы, склад, импорт из Китая, налоги и аналитика — карточки как в привычном кабинете селлера.",
    )

    from analitik_importa.ui.common import book

    snap = channel_snapshot(s, book())
    chips = [
        ("Ozon", snap["ozon"]),
        ("Wildberries", snap["wb"]),
        ("Яндекс.Маркет", snap["ym"]),
        ("Мегамаркет", snap["mega"]),
        ("Авито", snap["avito"]),
        ("Сайт", snap["site"]),
        ("MPSTATS", bool(s.mpstats_token) and not s.use_api_stubs),
    ]
    st.markdown(
        " ".join(badge(f"● {n}", "#10b981" if ok else "#94a3b8") for n, ok in chips),
        unsafe_allow_html=True,
    )
    st.write("")

    section = st.session_state.get("my_store_section", "overview")
    if section == "overview":
        settings_card_grid(
            [
                settings_card(
                    "Настройки магазина",
                    "⚙️",
                    [
                        ("Карточка магазина и ключи", "shop", False),
                        ("Налоги", "tax", False),
                        ("Валюты и курс ¥→₽", "import", False),
                        ("Мультисклад (свой + FBO/FBS)", "products", False),
                    ],
                ),
                settings_card(
                    "Оформление заказа",
                    "🛒",
                    [
                        ("Оплата (текст на сайте)", "checkout", False),
                        ("Доставка FBS / FBO / DBS", "checkout", False),
                        ("Заказ в один клик", "site", False),
                        ("Клиенты", "checkout", False),
                    ],
                ),
                settings_card(
                    "Настройки сайта",
                    "🖥️",
                    [
                        ("Страницы и документы", "site", False),
                        ("SEO / robots.txt", "site", False),
                        ("Домен (заготовка)", "site", False),
                    ],
                ),
                settings_card(
                    "Настройки товаров",
                    "📦",
                    [
                        ("Каталог и себестоимость", "products", False),
                        ("Цены и остатки", "products", False),
                        ("Импорт / экспорт CSV", "products", False),
                    ],
                ),
                settings_card(
                    "Каналы продаж",
                    "📡",
                    [
                        ("Регистрация магазина и API-ключи", "register", False),
                        ("Ozon / Wildberries", "channels", False),
                        ("Яндекс.Маркет / Мегамаркет / Авито", "channels", False),
                        ("Реклама Ozon Performance", "channels", False),
                    ],
                ),
                settings_card(
                    "Импорт и аналитика",
                    "🇨🇳",
                    [
                        ("Сроки поставки и страховой запас", "import", False),
                        ("Юнит-экономика и комиссии", "import", False),
                        ("MPSTATS / eBay / Amazon", "analytics", False),
                    ],
                ),
            ]
        )
        cols = st.columns(4)
        labels = [
            ("register", "Регистрация"),
            ("channels", "Каналы"),
            ("import", "Импорт"),
            ("analytics", "Аналитика"),
        ]
        for col, (key, title) in zip(cols, labels):
            if col.button(title, key=f"ms_btn_{key}", width="stretch"):
                _goto(key)
                st.rerun()
        st.caption("Выберите карточку-раздел кнопками ниже или откройте нужный экран из меню слева.")
        st.divider()

    # Section switcher (InSales-like: one settings space, many groups)
    choice = st.segmented_control(
        "Раздел",
        ["Обзор", *SECTIONS.values()],
        default="Обзор" if section == "overview" else SECTIONS.get(section, "Обзор"),
        key="my_store_seg",
    )
    if choice == "Обзор":
        if section != "overview":
            st.session_state["my_store_section"] = "overview"
        # overview cards already shown
        if section == "overview":
            pass
        else:
            st.rerun()
        _footer()
        return

    # map label → key
    key = next((k for k, v in SECTIONS.items() if v == choice), "shop")
    st.session_state["my_store_section"] = key

    if key == "shop":
        _section_shop(s)
    elif key == "register":
        from analitik_importa.ui.shop_registry import render_shop_registry

        render_shop_registry(embed=True)
    elif key == "checkout":
        st.info("Тексты оплаты и доставки для покупателей — в канале «Сайт» и разделе «Доставка».")
        c1, c2, c3 = st.columns(3)
        if c1.button("Сайт", width="stretch"):
            st.switch_page(nav.page("storefront"))
        if c2.button("Доставка", width="stretch"):
            st.switch_page(nav.page("delivery"))
        if c3.button("Клиенты", width="stretch"):
            st.switch_page(nav.page("customers"))
    elif key == "site":
        st.info("Витрина, SEO и страницы магазина.")
        if st.button("Открыть канал Сайт", type="primary"):
            st.switch_page(nav.page("storefront"))
    elif key == "products":
        c1, c2, c3 = st.columns(3)
        if c1.button("Каталог", width="stretch"):
            st.switch_page(nav.page("catalog"))
        if c2.button("Цены и остатки", width="stretch"):
            st.switch_page(nav.page("prices_stocks"))
        if c3.button("Импорт/Экспорт", width="stretch"):
            st.switch_page(nav.page("import_export"))
        _section_stock(s)
    elif key == "channels":
        _section_channels(s)
    elif key == "import":
        _section_import(s)
    elif key == "tax":
        _section_tax(s)
    elif key == "analytics":
        _section_analytics(s)

    _footer()


def _footer() -> None:
    st.divider()
    if cabinet_env_writes_allowed():
        st.caption(f"Файл настроек: `{ENV_PATH}` · база: `{DB_PATH}`")
    else:
        st.caption(f"Параметры кабинета хранятся у аккаунта · база: `{DB_PATH}`")


def _section_shop(s) -> None:
    st.markdown("#### Карточка магазина")
    st.caption("Analitik Importa — операторский кабинет селлера и импорта из Китая.")
    _section_channels(s)


def _section_channels(s) -> None:
    st.markdown("#### Кабинеты маркетплейсов")
    if not cabinet_env_writes_allowed():
        st.info(
            "Ключи Seller API хранятся в реестре магазинов вашего аккаунта. "
            "Общий `.env` кабинету арендатора недоступен."
        )
        st.page_link(nav.page("shops"), label="Регистрация магазинов")
        return
    with st.form("ms_mp_keys"):
        st.markdown("##### Ozon")
        c1, c2 = st.columns([1, 2])
        ozon_id = c1.text_input("Client-Id", value=s.ozon_client_id)
        ozon_key = c2.text_input("API-ключ Ozon", value=s.ozon_api_key, type="password")
        c1, c2 = st.columns([1, 2])
        perf_id = c1.text_input("Performance Client ID", value=s.ozon_perf_client_id)
        perf_secret = c2.text_input("Performance Secret", value=s.ozon_perf_client_secret, type="password")
        st.markdown("##### Wildberries")
        wb_token = st.text_input("Токен WB", value=s.wb_api_token, type="password")
        st.markdown("##### Яндекс.Маркет")
        c1, c2 = st.columns([1, 2])
        ym_id = c1.text_input("Campaign ID", value=s.ym_campaign_id)
        ym_token = c2.text_input("Api-Key ЯМ", value=s.ym_api_token, type="password")
        st.markdown("##### Мегамаркет")
        mega = st.text_input("API-токен Мегамаркет", value=s.megamarket_token, type="password")
        st.markdown("##### Авито")
        c1, c2 = st.columns(2)
        av_id = c1.text_input("Avito Client ID", value=s.avito_client_id)
        av_secret = c2.text_input("Avito Client Secret", value=s.avito_client_secret, type="password")
        if st.form_submit_button("Сохранить ключи", type="primary"):
            save(
                {
                    "OZON_CLIENT_ID": ozon_id.strip(),
                    "OZON_API_KEY": ozon_key.strip(),
                    "OZON_PERF_CLIENT_ID": perf_id.strip(),
                    "OZON_PERF_CLIENT_SECRET": perf_secret.strip(),
                    "WB_API_TOKEN": wb_token.strip(),
                    "YM_CAMPAIGN_ID": ym_id.strip(),
                    "YM_API_TOKEN": ym_token.strip(),
                    "MEGAMARKET_TOKEN": mega.strip(),
                    "AVITO_CLIENT_ID": av_id.strip(),
                    "AVITO_CLIENT_SECRET": av_secret.strip(),
                }
            )
    c1, c2, c3, c4, c5 = st.columns(5)
    if c1.button("Ozon", width="stretch", disabled=not (s.ozon_client_id and s.ozon_api_key)):
        from analitik_importa.clients.ozon_seller import OzonSellerClient

        def _ozon_ping() -> str:
            r = OzonSellerClient(s).check()
            if not r.get("ok"):
                raise RuntimeError(str(r.get("error") or "проверка не прошла"))
            return f"{r.get('company') or 'Ozon'}, товаров: {r.get('products')}"

        check("Ozon", _ozon_ping)
    if c2.button("WB", width="stretch", disabled=not s.wb_api_token):
        from analitik_importa.clients.wb_seller import WbSellerClient

        def _wb_ping() -> str:
            r = WbSellerClient(s).check()
            if not r.get("ok"):
                raise RuntimeError(str(r.get("error") or "проверка не прошла"))
            return str(r.get("name") or "OK")

        check("Wildberries", _wb_ping)
    if c3.button("ЯМ", width="stretch"):
        st.switch_page(nav.page("channel_ym"))
    if c4.button("Мега", width="stretch"):
        st.switch_page(nav.page("channel_mega"))
    if c5.button("Авито", width="stretch"):
        st.switch_page(nav.page("channel_avito"))

    st.markdown("#### Статусы доп. кабинетов")
    from analitik_importa.shop_credentials import cabinet_channel_connected
    from analitik_importa.ui.common import book as cabinet_book

    scoped = cabinet_book()
    for stt in all_extra_statuses(s):
        connected = cabinet_channel_connected(scoped, s, stt.channel)
        detail = stt.detail if stt.connected or not connected else "Магазин есть в реестре аккаунта"
        st.markdown(
            f"**{stt.label}** · "
            + badge("подключён" if connected else "не подключён", "#10b981" if connected else "#94a3b8")
            + f" · {detail}",
            unsafe_allow_html=True,
        )


def _section_stock(s) -> None:
    st.markdown("#### Склад и закупки (дни)")
    with st.form("ms_stock"):
        c1, c2, c3, c4 = st.columns(4)
        lead = c1.number_input("Срок из Китая, дн.", min_value=1, value=s.lead_time_days)
        safety = c2.number_input("Страховой запас, дн.", min_value=0, value=s.safety_days)
        cover = c3.number_input("Покрытие после прихода, дн.", min_value=1, value=s.cover_days)
        window = c4.number_input("Окно продаж, дн.", min_value=7, max_value=90, value=s.sales_window_days)
        if st.form_submit_button("Сохранить", type="primary"):
            save({"LEAD_TIME_DAYS": lead, "SAFETY_DAYS": safety, "COVER_DAYS": cover, "SALES_WINDOW_DAYS": window})


def _section_import(s) -> None:
    st.markdown("#### Юнит-экономика импорта")
    with st.form("ms_econ"):
        c1, c2, c3, c4 = st.columns(4)
        rate = c1.number_input("Курс ¥ → ₽", min_value=0.1, value=float(s.cny_rub_rate), step=0.1)
        cargo = c2.number_input("Карго, ₽/кг", min_value=0.0, value=float(s.cargo_per_kg_rub), step=10.0)
        weight = c3.number_input("Вес по умолчанию, кг", min_value=0.01, value=float(s.default_weight_kg), step=0.05)
        target = c4.number_input("Целевая маржа, %", min_value=1.0, value=float(s.target_margin_pct), step=1.0)
        c1, c2, c3, c4 = st.columns(4)
        c_wb = c1.number_input("Комиссия WB, %", min_value=0.0, value=float(s.commission_wb_pct), step=0.5)
        c_oz = c2.number_input("Комиссия Ozon, %", min_value=0.0, value=float(s.commission_ozon_pct), step=0.5)
        c_ym = c3.number_input("Комиссия ЯМ, %", min_value=0.0, value=float(s.commission_ym_pct), step=0.5)
        c_av = c4.number_input("Комиссия Avito, %", min_value=0.0, value=float(s.commission_avito_pct), step=0.5)
        c1, c2 = st.columns(2)
        ads = c1.number_input("Реклама, % от цены", min_value=0.0, value=float(s.ads_pct), step=0.5)
        defect = c2.number_input("Брак и возвраты, %", min_value=0.0, value=float(s.defect_pct), step=0.5)
        if st.form_submit_button("Сохранить", type="primary"):
            save(
                {
                    "CNY_RUB_RATE": rate,
                    "CARGO_PER_KG_RUB": cargo,
                    "DEFAULT_WEIGHT_KG": weight,
                    "TARGET_MARGIN_PCT": target,
                    "COMMISSION_WB_PCT": c_wb,
                    "COMMISSION_OZON_PCT": c_oz,
                    "COMMISSION_YM_PCT": c_ym,
                    "COMMISSION_AVITO_PCT": c_av,
                    "ADS_PCT": ads,
                    "DEFECT_PCT": defect,
                }
            )
    _section_stock(s)


def _section_tax(s) -> None:
    with st.form("ms_tax"):
        modes = list(TAX_MODES)
        mode = st.selectbox(
            "Система налогообложения",
            modes,
            index=modes.index(s.tax_mode) if s.tax_mode in modes else 0,
            format_func=TAX_MODES.get,
        )
        rate = st.number_input("Ставка, %", min_value=0.0, max_value=50.0, value=float(s.tax_rate_pct), step=0.5)
        if st.form_submit_button("Сохранить", type="primary"):
            save({"TAX_MODE": mode, "TAX_RATE_PCT": rate})


def _section_analytics(s) -> None:
    from analitik_importa.ui.common import cabinet_env_writes_allowed

    if not cabinet_env_writes_allowed():
        st.info(
            "Ключи MPSTATS / eBay / Amazon задаёт оператор платформы. "
            "В кабинете аккаунта они не отображаются и не пишутся в общий `.env`."
        )
        return
    with st.form("ms_analytics"):
        stubs = st.toggle("Тестовые данные eBay / MPSTATS / Amazon", value=s.use_api_stubs)
        mpstats = st.text_input("MPSTATS токен", value=s.mpstats_token, type="password")
        c1, c2 = st.columns(2)
        ebay_id = c1.text_input("eBay Client ID", value=s.ebay_client_id)
        ebay_secret = c2.text_input("eBay Client Secret", value=s.ebay_client_secret, type="password")
        c1, c2, c3 = st.columns(3)
        amz_id = c1.text_input("Amazon Credential ID", value=s.amazon_credential_id)
        amz_secret = c2.text_input("Amazon Secret", value=s.amazon_credential_secret, type="password")
        amz_tag = c3.text_input("Partner Tag", value=s.amazon_partner_tag)
        ym_cookie = ""
        amz_cookie = ""
        if s.saas_mode:
            st.info("В SaaS cookie автопоиска не используются.")
        else:
            ym_cookie = st.text_area("Yandex Market Cookie (автопоиск)", value=s.yandex_market_cookie, height=70)
            amz_cookie = st.text_area("Amazon Cookie (автопоиск)", value=s.amazon_cookie, height=70)
        if st.form_submit_button("Сохранить", type="primary"):
            payload = {
                "USE_API_STUBS": stubs,
                "MPSTATS_TOKEN": mpstats.strip(),
                "EBAY_CLIENT_ID": ebay_id.strip(),
                "EBAY_CLIENT_SECRET": ebay_secret.strip(),
                "AMAZON_CREDENTIAL_ID": amz_id.strip(),
                "AMAZON_CREDENTIAL_SECRET": amz_secret.strip(),
                "AMAZON_PARTNER_TAG": amz_tag.strip(),
            }
            if not s.saas_mode:
                payload["YANDEX_MARKET_COOKIE"] = ym_cookie.strip()
                payload["AMAZON_COOKIE"] = amz_cookie.strip()
            save(payload)
