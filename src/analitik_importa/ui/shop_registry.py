"""Регистрация магазинов селлера: имя + API-ключи канала, сохранение и проверка.

Ключи хранятся в SQLite по shop_id. Запись в `.env` — только по явной галочке
«Сделать основными» (для CLI и legacy-пути).
"""

from __future__ import annotations

import streamlit as st

from analitik_importa.env_store import update_env
from analitik_importa.shop_credentials import CREDENTIAL_TO_ENV, env_payload_from_credentials
from analitik_importa.storage import SHOP_CHANNELS, SHOP_STATUSES, Book
from analitik_importa.ui.channel_keys_form import CHANNEL_KEY_FIELDS, verify_channel_credentials
from analitik_importa.ui.common import _snapshot, badge, book, page_hero, settings

# Shared with channel pages — single source of field labels.
CHANNEL_FIELDS = CHANNEL_KEY_FIELDS

# Back-compat alias for older imports / tests.
ENV_MAP = CREDENTIAL_TO_ENV


def _promote_to_env(credentials: dict[str, str]) -> None:
    """Optional: copy shop keys into global `.env` (CLI / single-cabinet default)."""
    from analitik_importa.config import get_settings

    from analitik_importa.ui.common import cabinet_env_writes_allowed

    if get_settings().saas_mode or not cabinet_env_writes_allowed():
        st.error("Ключи магазинов аккаунта нельзя копировать в общий .env.")
        return
    payload = env_payload_from_credentials(credentials)
    if payload:
        update_env(payload)
        _snapshot.clear()
        st.cache_data.clear()
        st.toast("Ключи скопированы в .env как основные", icon="✅")


def _verify_channel(channel: str, credentials: dict[str, str], base) -> tuple[bool, str]:
    return verify_channel_credentials(channel, credentials, base)


def render_shop_registry(*, embed: bool = True) -> None:
    """Form + list. Used inside Мой магазин and Каналы."""
    if not embed:
        page_hero(
            "🏪",
            "Регистрация магазинов",
            "Ключи хранятся у каждого магазина отдельно и привязаны к вашему аккаунту.",
        )

    with st.container(border=True):
        st.markdown("#### Как это работает")
        st.markdown(
            """
1. Один **аккаунт** (email/пароль) — много **кабинетов МП** (Ozon, WB, eBay…). Отдельный login на магазин не нужен.
2. Выберите **канал** и вставьте **API-ключи** — они сохраняются у магазина (`shop_id`) и привязаны к вашему `user_id`.
3. **«Зарегистрировать и проверить»** — ping API (без выдуманных продаж).
4. Несколько кабинетов одного канала хранятся только в базе аккаунта.

Для **eBay / Amazon / AliExpress / VK** сначала откройте карточку канала в «Добавить канал».
            """
        )
        c1, c2, c3 = st.columns(3)
        c1.link_button("Добавить канал (карточки)", "/channels", width="stretch")
        c2.link_button("Документация Ozon Seller API", "https://docs.ozon.ru/api/seller/", width="stretch")
        c3.link_button("Документация WB API", "https://dev.wildberries.ru/", width="stretch")

    from analitik_importa.ui.account import is_demo_mode, require_cabinet_access

    b: Book = book()
    s = settings()
    uid = require_cabinet_access()
    if uid is None and is_demo_mode():
        st.info("Демо: магазины не привязываются к реальному аккаунту.")

    st.markdown("#### Зарегистрировать магазин")
    st.caption(
        "Поля ключей зависят от выбранного канала. Пустая форма для «Сайт» — нормально: "
        "внешние API не нужны."
    )
    if uid is not None:
        from analitik_importa.accounts import shop_limit_for_plan

        user = b.get_user(int(uid)) or {}
        limit = shop_limit_for_plan(str(user.get("plan_id") or "trial"))
        used = b.count_shops_for_user(int(uid), active_only=True)
        if limit is None:
            st.caption(f"Магазинов в тарифе: {used} · без лимита.")
        else:
            st.caption(f"Магазинов в тарифе: {used} из {limit}.")
    with st.form("shop_register", clear_on_submit=True):
        c1, c2 = st.columns([2, 1])
        name = c1.text_input("Название магазина", placeholder="Например: ИП Иванов · Ozon")
        pref = st.session_state.get("shop_reg_pref_channel") or "ozon"
        keys = list(SHOP_CHANNELS.keys())
        idx = keys.index(pref) if pref in keys else 0
        channel = c2.selectbox(
            "Канал",
            keys,
            index=idx,
            format_func=lambda k: SHOP_CHANNELS[k],
        )
        note = st.text_input("Заметка (опционально)")
        creds: dict[str, str] = {}
        fields = CHANNEL_FIELDS.get(channel, [])
        if fields:
            st.caption("API-ключи / токены этого кабинета (сохраняются в базе у магазина)")
            cols = st.columns(2)
            for i, (key, label, secret) in enumerate(fields):
                with cols[i % 2]:
                    creds[key] = st.text_input(
                        label,
                        type="password" if secret else "default",
                        key=f"reg_{channel}_{key}",
                    )
        else:
            st.caption("Для сайта внешние API-ключи не нужны.")
        promote = False
        from analitik_importa.ui.common import cabinet_env_writes_allowed

        if cabinet_env_writes_allowed():
            promote = st.checkbox(
                "Сделать основными в .env (для CLI и старых экранов)",
                value=False,
                help="По умолчанию ключи только в карточке магазина — можно держать несколько кабинетов одного канала.",
            )
        submitted = st.form_submit_button("Зарегистрировать и проверить", type="primary")
        if submitted:
            if not name.strip():
                st.error("Укажите название магазина")
            else:
                clean = {k: (v or "").strip() for k, v in creds.items()}
                try:
                    shop_id = b.add_shop(
                        name,
                        channel,
                        credentials=clean,
                        note=note,
                        status="draft",
                        user_id=uid,
                    )
                except ValueError as exc:
                    st.error(str(exc))
                    shop_id = 0
                if shop_id:
                    ok, detail = _verify_channel(channel, clean, s)
                    b.update_shop(
                        shop_id,
                        status="connected" if ok else "error",
                        last_check_detail=detail,
                    )
                    if ok and clean and promote:
                        _promote_to_env(clean)
                    if ok:
                        msg = f"Магазин «{name}» зарегистрирован · {detail}"
                        if not promote and clean:
                            msg += " · ключи только в базе (не в .env)"
                        st.success(msg)
                    else:
                        st.warning(f"Магазин сохранён, но проверка не прошла: {detail}")
                    st.rerun()

    st.markdown("#### Мои магазины")
    rows = b.shops(active_only=True, user_id=uid) if uid is not None else b.shops(active_only=True)
    if not rows:
        st.info("Пока нет зарегистрированных магазинов — заполните форму выше.")
        return

    for shop in rows:
        ch = SHOP_CHANNELS.get(shop["channel"], shop["channel"])
        status = SHOP_STATUSES.get(shop["status"], shop["status"])
        color = {"connected": "#10b981", "error": "#dc2626", "draft": "#94a3b8", "disabled": "#94a3b8"}.get(
            shop["status"], "#94a3b8"
        )
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.markdown(
                f"**{shop['name']}** · {ch}  \n"
                + badge(status, color)
                + f' <span class="hint">{shop.get("last_check_detail") or "проверка ещё не выполнялась"}</span>',
                unsafe_allow_html=True,
            )
            if c2.button("Проверить", key=f"shop_check_{shop['id']}", width="stretch"):
                creds = shop.get("credentials") or {}
                ok, detail = _verify_channel(shop["channel"], {k: str(v) for k, v in creds.items()}, settings())
                b.update_shop(shop["id"], status="connected" if ok else "error", last_check_detail=detail)
                st.rerun()
            if c3.button("Отключить", key=f"shop_off_{shop['id']}", width="stretch"):
                b.delete_shop(shop["id"])
                st.rerun()
            with st.expander("Изменить ключи"):
                fields = CHANNEL_FIELDS.get(shop["channel"], [])
                existing = shop.get("credentials") or {}
                with st.form(f"shop_edit_{shop['id']}"):
                    new_creds: dict[str, str] = {}
                    for key, label, secret in fields:
                        shown = "" if secret else str(existing.get(key) or "")
                        new_creds[key] = st.text_input(
                            label,
                            value=shown,
                            type="password" if secret else "default",
                            placeholder="оставьте пустым, чтобы не менять" if secret and existing.get(key) else "",
                            key=f"edit_{shop['id']}_{key}",
                        )
                    new_name = st.text_input("Название", value=shop["name"], key=f"edit_name_{shop['id']}")
                    promote = False
                    if cabinet_env_writes_allowed():
                        promote = st.checkbox(
                            "Скопировать в .env как основные",
                            value=False,
                            key=f"edit_promote_{shop['id']}",
                        )
                    if st.form_submit_button("Сохранить ключи"):
                        clean = {k: (v or "").strip() for k, v in new_creds.items()}
                        for key, _label, secret in fields:
                            if secret and not clean.get(key) and existing.get(key):
                                clean[key] = str(existing.get(key) or "")
                        ok, detail = _verify_channel(shop["channel"], clean, settings())
                        b.update_shop(
                            shop["id"],
                            name=new_name,
                            credentials=clean,
                            status="connected" if ok else "error",
                            last_check_detail=detail,
                        )
                        if ok and clean and promote:
                            _promote_to_env(clean)
                        st.rerun()


def page_shop_registry() -> None:
    render_shop_registry(embed=False)
