"""Единая страница канала МП: описание → ключи → статус → данные магазина."""

from __future__ import annotations

import streamlit as st

from analitik_importa.ui.channel_brands import logo_path
from analitik_importa.ui.channel_keys_form import (
    channel_settings,
    render_channel_keys_block,
    render_connection_status,
)
from analitik_importa.ui.channel_landings import CHANNEL_LANDINGS
from analitik_importa.ui.common import book, fmt_num, fmt_rub, page_hero


def _render_description(channel: str) -> None:
    meta = CHANNEL_LANDINGS.get(channel) or {}
    with st.container(border=True):
        st.markdown("#### Что это за канал и зачем подключать")
        st.write(meta.get("description") or meta.get("blurb") or "")
        need = meta.get("need") or []
        if need:
            st.markdown("**Что понадобится:**")
            for item in need:
                st.markdown(f"- {item}")


def _render_shop_snapshot(channel: str, connected: bool) -> None:
    with st.container(border=True):
        st.markdown("#### Данные магазина")
        if not connected:
            st.info("Пока не подключено. Введите API-ключи выше — здесь появятся название, остатки и заказы.")
            return

        s = channel_settings(channel)
        try:
            if channel == "wb":
                from analitik_importa.clients.wb_seller import WbSellerClient

                if s.use_api_stubs:
                    st.caption("Сейчас включены stubs — живые остатки/заказы появятся при USE_API_STUBS=false.")
                    st.success("Ключ принят. Магазин в реестре подключён.")
                    return
                client = WbSellerClient(s)
                info = client.seller_info()
                cards = client.cards()
                stocks = client.stocks()
                orders = client.orders(s.sales_window_days)
                name = info.get("name") or info.get("tradeMark") or "Wildberries"
                st.markdown(f"**{name}**")
                total_stock = sum(int(x.get("qty") or 0) for x in stocks)
                live = [o for o in orders if not o.get("cancelled")]
                c1, c2, c3 = st.columns(3)
                c1.metric("Карточек", fmt_num(len(cards)))
                c2.metric("Остаток на складах WB", f"{fmt_num(total_stock)} шт")
                c3.metric(f"Заказов за {s.sales_window_days} дн.", fmt_num(len(live)))
                return

            if channel == "ozon":
                from analitik_importa.clients.ozon_seller import OzonSellerClient

                if s.use_api_stubs:
                    st.caption("Сейчас включены stubs — живые данные появятся при USE_API_STUBS=false.")
                    st.success("Ключи приняты. Магазин в реестре подключён.")
                    return
                client = OzonSellerClient(s)
                info = client.seller_info()
                company = (info.get("company") or {}).get("name") or "Ozon"
                products = client.list_products()
                offer_ids = [p["offer_id"] for p in products if p.get("offer_id")]
                details = client.product_details(offer_ids) if offer_ids else []
                stock = sum(int(d.get("stock_present") or 0) for d in details)
                st.markdown(f"**{company}**")
                c1, c2 = st.columns(2)
                c1.metric("Товаров", fmt_num(len(details) or len(products)))
                c2.metric("Остаток", f"{fmt_num(stock)} шт")
                return

            if channel == "ym":
                from analitik_importa.clients.channel_cabinets import ym_status

                stt = ym_status(s)
                st.success(stt.detail if stt.connected else "Ключи сохранены.")
                st.caption("Заказы и остатки ЯМ подтягиваются в общую ленту по мере sync Partner API.")
                return

            if channel == "mega":
                from analitik_importa.clients.channel_cabinets import megamarket_status

                stt = megamarket_status(s)
                st.success(stt.detail if stt.connected else "Токен сохранён.")
                st.caption(
                    "У Мегамаркета полный live-склад подключается поэтапно. "
                    "Токен уже в реестре — его видит «Регистрация магазинов» и sync."
                )
                return

            if channel == "avito":
                from analitik_importa.clients.channel_cabinets import avito_status

                stt = avito_status(s)
                st.success(stt.detail if stt.connected else "Ключи сохранены.")
                return

            # Catalog / ads signals
            shop = next((x for x in book().shops(channel=channel, active_only=True)), None)
            detail = (shop or {}).get("last_check_detail") or "Ключи сохранены в реестре магазинов."
            st.success(str(detail))
            if channel in {"ebay", "amazon"}:
                st.caption("Канал используется как внешний сигнал цены/каталога в анализе ниши.")
            elif channel in {"aliexpress", "vk"}:
                st.caption("Ключи сохранены. Полный обмен данными расширяется по мере готовности API.")
        except Exception as exc:
            st.warning(f"Ключи есть, но данные магазина сейчас не загрузились: {exc}")


def render_channel_page(channel: str) -> None:
    """Описание + инструкция/ключи + статус + снимок магазина."""
    meta = CHANNEL_LANDINGS.get(channel) or {}
    title = meta.get("title") or channel
    page_hero(meta.get("emoji") or "🏪", title, meta.get("blurb") or "", logo_key=channel)

    logo = logo_path(channel)
    if logo:
        st.image(str(logo), width=96)

    connected = render_connection_status(channel)
    _render_description(channel)
    render_channel_keys_block(channel)
    _render_shop_snapshot(channel, connected)

    # Useful links
    with st.container(border=True):
        st.markdown("#### Ссылки")
        links = [
            ("Кабинет партнёра", meta.get("cabinet_url")),
            ("Где взять ключи", meta.get("keys_url")),
            ("Документация API", meta.get("docs_url")),
        ]
        shown = [(lab, url) for lab, url in links if url]
        if not shown:
            st.caption("Внешние ссылки не требуются.")
        else:
            cols = st.columns(min(3, len(shown)))
            for i, (lab, url) in enumerate(shown):
                cols[i % len(cols)].link_button(lab, url, width="stretch")
