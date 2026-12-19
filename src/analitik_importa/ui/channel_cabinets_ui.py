"""Deprecated: отдельные кабинеты Мега/ЯМ/Авито с формами ключей удалены.

Ключи и статус — на страницах каналов (`channel_page` / `channel_keys_form`)
и в «Регистрация магазинов». Файл оставлен, чтобы старые импорты не ломали пакет.
"""

from __future__ import annotations

import streamlit as st

from analitik_importa.ui import nav


def page_ym() -> None:
    st.switch_page(nav.page("channel_ym"))


def page_megamarket() -> None:
    st.switch_page(nav.page("channel_mega"))


def page_avito() -> None:
    st.switch_page(nav.page("channel_avito"))
