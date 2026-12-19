"""Продвижение: хаб каналов + единая сводка рекламы по магазинам."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from analitik_importa.clients.channel_ads import collect_channel_ads
from analitik_importa.demo_data import DEMO_BANNER, demo_ads_bundle
from analitik_importa.ui import nav
from analitik_importa.ui.account import is_demo_mode
from analitik_importa.ui.common import Kpi, book, fmt_num, fmt_rub, kpi_row, page_hero, promo_card, settings


CHANNELS = [
    {
        "title": "Реклама Ozon",
        "text": "Performance API: кампании, ставки CPC/CPO, расход и ДРР. Управление — в «Реклама Ozon».",
        "art": "OZ",
        "bg": "#005bff",
        "action": "ads",
        "url": None,
    },
    {
        "title": "Реклама Wildberries",
        "text": "Promotion API: кампании, показы, клики, расход. Токен с категорией «Продвижение».",
        "art": "WB",
        "bg": "#cb11ab",
        "action": None,
        "url": "https://dev.wildberries.ru/docs/openapi/promotion",
    },
    {
        "title": "Яндекс.Маркет · буст",
        "text": "Partner API: ставки буста продаж (business bids). Показы/расход — в отчёте кабинета.",
        "art": "ЯМ",
        "bg": "#fc0",
        "action": None,
        "url": "https://yandex.ru/dev/market/partner-api/doc/ru/step-by-step/boost",
    },
    {
        "title": "Авито · продвижение",
        "text": "Promotion API: активные VAS/BBIP по объявлениям (чтение). Управление ставками CPC — нет.",
        "art": "AV",
        "bg": "#00aaff",
        "action": None,
        "url": "https://developers.avito.ru/",
    },
    {
        "title": "Мегамаркет · отчёт",
        "text": "Report API ads: асинхронный отчёт по кампаниям (чтение). Управления ставками через API нет.",
        "art": "ММ",
        "bg": "#00a34d",
        "action": None,
        "url": "https://openapi.megamarket.ru/report/description",
    },
    {
        "title": "VK Реклама",
        "text": "Внешний кабинет ads.vk.com — API рекламы в Analitik Importa пока не подключён.",
        "art": "VK",
        "bg": "#0077ff",
        "action": None,
        "url": "https://ads.vk.com/",
    },
    {
        "title": "Яндекс Директ",
        "text": "Внешний кабинет. Не путать с бустом Яндекс.Маркета.",
        "art": "Я",
        "bg": "#ffcc00",
        "action": None,
        "url": "https://direct.yandex.ru/",
    },
]


def page_promotion() -> None:
    page_hero(
        "🚀",
        "Каналы рекламы",
        "Сводка по магазинам: кампании, показы, клики, расход и ставки. Где API позволяет — управление в кабинете канала.",
    )
    s = settings()
    days = st.slider("Период статистики, дней", min_value=1, max_value=31, value=7, key="promo_ads_days")
    st.caption(f"Окно: {(date.today() - timedelta(days=days - 1))} — {date.today()}")

    st.markdown("#### Статус по каналам")
    demo = is_demo_mode()
    if demo:
        st.warning(DEMO_BANNER)
        statuses = demo_ads_bundle(days=days)
    else:
        with st.spinner("Загружаю рекламные кабинеты…"):
            statuses = collect_channel_ads(s, book(), days=days, demo_if_empty=False)

    cols = st.columns(min(4, len(statuses)))
    for i, stt in enumerate(statuses):
        with cols[i % len(cols)]:
            if demo or stt.is_demo:
                mark = "● демо"
                color = "#f59e0b"
            elif stt.connected:
                mark = "● подключён"
                color = "#10b981"
            else:
                mark = "● нет ключей"
                color = "#94a3b8"
            st.markdown(f"**{stt.label}**")
            st.markdown(
                f'<span style="color:{color};font-weight:650">{mark}</span>',
                unsafe_allow_html=True,
            )
            st.caption(stt.detail[:160])
            if stt.can_manage_bids and stt.connected and not stt.is_demo and not demo:
                st.caption("можно менять ставки (где API умеет)")

    all_rows: list[dict] = []
    for stt in statuses:
        all_rows.extend(stt.rows)

    st.markdown("#### Кампании и метрики по магазинам")
    if not all_rows:
        st.info(
            "Нет данных. Подключите ключи рекламного API на страницах каналов "
            "или откройте демо-режим из раздела «Аккаунт»."
        )
    else:
        df = pd.DataFrame(all_rows)
        views = float(df["views"].sum()) if "views" in df else 0
        clicks = float(df["clicks"].sum()) if "clicks" in df else 0
        spent = float(df["spent"].sum()) if "spent" in df else 0
        kpi_row(
            [
                Kpi("Строк кампаний", fmt_num(len(df)), accent="#2f6fed"),
                Kpi("Показы", fmt_num(views), accent="#0ea5e9"),
                Kpi("Клики", fmt_num(clicks), accent="#8b5cf6"),
                Kpi("Расход", fmt_rub(spent), accent="#f59e0b"),
            ]
        )
        cols_show = [
            c
            for c in (
                "channel_label",
                "shop",
                "campaign_name",
                "campaign_id",
                "status",
                "views",
                "clicks",
                "spent",
                "orders",
                "bid",
                "bid_unit",
                "can_manage_bids",
                "period",
                "note",
            )
            if c in df.columns
        ]
        show = df[cols_show].rename(
            columns={
                "channel_label": "Канал",
                "shop": "Магазин",
                "campaign_name": "Кампания",
                "campaign_id": "ID",
                "status": "Статус",
                "views": "Показы",
                "clicks": "Клики",
                "spent": "Расход, ₽",
                "orders": "Заказы",
                "bid": "Ставка",
                "bid_unit": "Ед.",
                "can_manage_bids": "Упр. ставками",
                "period": "Период",
                "note": "Примечание",
            }
        )
        st.dataframe(show, hide_index=True, width="stretch")

    if st.button("Открыть управление рекламой Ozon", type="primary"):
        st.switch_page(nav.page("ads"))

    st.divider()
    st.markdown("#### Карточки каналов")
    for ch in CHANNELS:
        promo_card(ch["title"], ch["text"], ch["art"], ch["bg"])
        c1, c2 = st.columns([1, 1])
        if ch["action"]:
            if c1.button(f"Открыть · {ch['title']}", key=f"promo_{ch['title']}", width="stretch"):
                st.switch_page(nav.page(ch["action"]))
        if ch["url"]:
            c2.link_button("Документация / кабинет", ch["url"], width="stretch")

    st.divider()
    st.markdown("#### Что подключено и что нет")
    st.markdown(
        """
| Канал | Ключи | Чтение | Управление ставками |
|---|---|---|---|
| **Ozon** | Performance ID/Secret | кампании, показы, клики, расход | да (CPC ₽, CPO %) |
| **Wildberries** | токен + категория «Продвижение» | кампании + fullstats | да (через WB Ads API; UI управления — в кабинете WB) |
| **Яндекс.Маркет** | Campaign ID + Api-Key | ставки API-буста | да (PUT bids; в этом экране — чтение) |
| **Авито** | Client ID/Secret + scope promotion | активные VAS/BBIP | нет (только услуги) |
| **Мегамаркет** | Merchant token | запрос ads-отчёта | нет |
| **eBay** | нужны OAuth Marketing | не с Browse-ключами | — |
| **Amazon** | нужен Amazon Ads API | не с Creators-ключами | — |
| **VK / Директ** | внешние кабинеты | не подключены | — |
        """
    )


def page_abandoned_carts() -> None:
    from analitik_importa.ui.common import useful_cards

    page_hero("🧺", "Брошенные корзины", "Напоминания покупателям сайта, которые не оформили заказ.")
    with st.expander("Инструкция к разделу", expanded=True):
        st.markdown(
            """
**Для чего этот раздел**

Список незавершённых заказов с витрины «Сайт» — аналог брошенных корзин в кабинете селлера.
Помогает вернуть покупателя, который начал оформление, но не довёл заказ до оплаты.

**Какие данные показывает**

Заказы сайта со статусом «новый»: номер, SKU, количество и контакт покупателя.
Авто-письма и напоминания — в следующих релизах; полная лента — в «Заказы → Все заказы».
            """
        )
        useful_cards(
            [
                ("🧺", "Корзина сайта", "Пока учитываем незавершённые заказы витрины."),
                ("🛒", "Единая лента", "Все оформленные заказы смотрите в разделе «Заказы»."),
            ]
        )
    st.info("MVP: заказы с сайта хранятся в разделе Заказы. Авто-письма — в следующем релизе.")

    orders = [o for o in book().site_orders() if o["status"] == "new"]
    if not orders:
        st.caption("Новых незавершённых заказов сайта нет.")
    else:
        for o in orders:
            st.write(f"#{o['id']} · {o['sku']} × {o['qty']} · {o.get('customer_name') or o.get('phone') or 'гость'}")
