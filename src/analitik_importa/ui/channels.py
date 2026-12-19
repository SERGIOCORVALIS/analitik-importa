"""Sales channels hub: InSales-like cards + registration."""

from __future__ import annotations

import streamlit as st

from analitik_importa.ui.channel_landings import render_channel_cards
from analitik_importa.ui.common import page_hero
from analitik_importa.ui.shop_registry import render_shop_registry


def page_channels() -> None:
    page_hero(
        "➕",
        "Добавить канал",
        "Мегамаркет, Wildberries, Ozon, Яндекс.Маркет, AliExpress, ВКонтакте, Авито, eBay, Amazon — "
        "иконки, статус и подключение в один клик.",
    )
    t_cards, t_reg = st.tabs(["Доступные каналы", "Регистрация магазинов"])
    with t_cards:
        render_channel_cards()
    with t_reg:
        render_shop_registry(embed=True)
