"""Вложенные пункты канала «Сайт» — структура как в InSales."""

from __future__ import annotations

import streamlit as st

from analitik_importa.ui import nav
from analitik_importa.ui.common import book, page_hero
from analitik_importa.ui.storefront import page_storefront


def _site_page_editor(key: str, title: str, hero: str, blurb: str, *, height: int = 160) -> None:
    page_hero("🖥️", title, blurb)
    b = book()
    row = b.get_site_page(key) or {"title": title, "body": ""}
    body = st.text_area("Содержимое", value=row.get("body") or "", height=height, key=f"site_ed_{key}")
    c1, c2 = st.columns(2)
    if c1.button("Сохранить", type="primary", key=f"site_save_{key}"):
        b.set_site_page(key, title, body)
        st.success("Сохранено")
    if c2.button("Витрина", key=f"site_go_store_{key}"):
        st.switch_page(nav.page("storefront"))


def page_site_design() -> None:
    st.info("Полноценный theme-editor — следующий шаг. Сейчас задайте описание стиля и ссылку на бренд.")
    _site_page_editor(
        "design",
        "Дизайн",
        "🎨",
        "Заметки по оформлению витрины (палитра, шрифты, баннеры).",
        height=180,
    )


def page_site_data() -> None:
    _site_page_editor(
        "site_data",
        "Данные сайта",
        "🖥️",
        "Название, контакты и юридическая информация для витрины.",
    )


def page_site_pages_docs() -> None:
    page_hero("📄", "Страницы и документы", "Контентные страницы канала «Сайт».")
    b = book()
    pages = [p for p in b.site_pages() if p["key"] not in ("seo", "robots", "design", "site_data", "blog", "files", "domains", "payment", "counters")]
    if not pages:
        st.caption("Страниц пока нет — добавьте через витрину или форму ниже.")
    for page in pages:
        with st.expander(page["title"], expanded=False):
            body = st.text_area("Текст", value=page["body"], key=f"spd_{page['key']}", height=120)
            if st.button("Сохранить", key=f"spd_save_{page['key']}"):
                b.set_site_page(page["key"], page["title"], body)
                st.success("Сохранено")
    with st.form("add_site_page"):
        title = st.text_input("Новая страница", placeholder="О компании")
        key = st.text_input("Ключ (латиница)", placeholder="about")
        body = st.text_area("Текст", height=100)
        if st.form_submit_button("Добавить") and key and title:
            b.set_site_page(key.strip(), title.strip(), body)
            st.success("Страница добавлена")
            st.rerun()


def page_site_blog() -> None:
    _site_page_editor(
        "blog",
        "Блог и статьи",
        "✍️",
        "Черновики статей и анонсы для витрины.",
        height=200,
    )


def page_site_files() -> None:
    _site_page_editor(
        "files",
        "Файлы",
        "📎",
        "Список файлов / ссылок для витрины (прайсы, инструкции).",
    )


def page_site_domains() -> None:
    page_hero("🌐", "Домены", "Домен витрины и служебные записи.")
    b = book()
    row = b.get_site_page("domains") or {"title": "Домены", "body": ""}
    domain = st.text_input("Домен", value=(row.get("body") or "").strip(), placeholder="shop.example.com")
    if st.button("Сохранить домен", type="primary"):
        b.set_site_page("domains", "Домены", domain)
        st.success("Сохранено")
    st.caption("DNS и SSL настраиваются у регистратора — здесь хранится целевой домен.")


def page_site_delivery_methods() -> None:
    page_hero("🚚", "Способы доставки", "Текст доставки для покупателей сайта.")
    b = book()
    page = b.get_site_page("delivery") or {"title": "Доставка", "body": ""}
    body = st.text_area("Описание доставки на витрине", value=page.get("body") or "", height=160)
    c1, c2 = st.columns(2)
    if c1.button("Сохранить", type="primary"):
        b.set_site_page("delivery", "Доставка", body)
        st.success("Сохранено")
    if c2.button("Схемы FBS / FBO / DBS"):
        st.switch_page(nav.page("delivery"))


def page_site_payment_methods() -> None:
    _site_page_editor(
        "payment",
        "Способы оплаты",
        "💳",
        "Текст способов оплаты для витрины (без реальных платёжных шлюзов).",
    )


def page_site_counters() -> None:
    _site_page_editor(
        "counters",
        "Счётчики и коды",
        "📊",
        "Метрика, пиксели и встраиваемые коды (хранятся как текст).",
        height=200,
    )


def page_site_vitrine() -> None:
    """Витрина — наш рабочий канал сайта."""
    page_storefront()
