"""Reviews / questions / reply templates — marketplace communications hub."""

from __future__ import annotations

import html
from collections import defaultdict
from typing import Any

import streamlit as st

from analitik_importa.communications import COMM_CHANNELS, COMM_LABELS, COMM_UNSUPPORTED, sync_communications
from analitik_importa.ui.channel_brands import CHANNEL_COLORS, logo_data_uri, logo_path
from analitik_importa.ui.common import book, page_hero, settings


def _channel_connected(s, channel: str) -> bool:
    from analitik_importa.shop_credentials import cabinet_channel_connected

    return cabinet_channel_connected(book(), s, channel)


def _nav_get() -> dict[str, str]:
    nav = st.session_state.get("dialogs_nav")
    if not isinstance(nav, dict) or "view" not in nav:
        nav = {"view": "hub"}
        st.session_state.dialogs_nav = nav
    return nav


def _nav_set(**kwargs: object) -> None:
    st.session_state.dialogs_nav = {k: str(v) if v is not None else "" for k, v in kwargs.items()}
    st.rerun()


def _channel_logo_html(channel: str, *, size: int = 36) -> str:
    uri = logo_data_uri(channel)
    color = CHANNEL_COLORS.get(channel, "#2b2d33")
    label = html.escape(COMM_LABELS.get(channel, channel))
    if uri:
        return (
            f'<img src="{uri}" alt="{label}" width="{size}" height="{size}" '
            f'style="object-fit:contain;border-radius:6px;background:{color};padding:4px;" />'
        )
    return (
        f'<div style="width:{size}px;height:{size}px;border-radius:6px;background:{color};'
        f'display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;'
        f'font-size:12px;">{html.escape(channel[:2].upper())}</div>'
    )


def _threads_from_messages(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group messages into dialog threads (latest message preview)."""
    by_thread: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        tid = str(row.get("thread_id") or row.get("external_id") or row.get("id") or "")
        if not tid:
            continue
        by_thread[tid].append(row)
    out: list[dict[str, Any]] = []
    for tid, items in by_thread.items():
        items_sorted = sorted(
            items,
            key=lambda r: (r.get("created_at") or r.get("synced_at") or "", r.get("id") or 0),
            reverse=True,
        )
        last = items_sorted[0]
        out.append(
            {
                "thread_id": tid,
                "preview": last.get("text") or "—",
                "author": last.get("author") or "покупатель",
                "created_at": last.get("created_at") or last.get("synced_at") or "",
                "count": len(items),
            }
        )
    out.sort(key=lambda t: t.get("created_at") or "", reverse=True)
    return out


def _render_sync_bar(s, b) -> None:
    counts = b.mp_comm_counts()
    c1, c2 = st.columns([2, 2])
    with c1:
        if st.button("↻ Синхронизировать сообщения и отзывы", type="primary", key="dialogs_sync_btn"):
            with st.spinner("Тянем чаты и отзывы с подключённых МП…"):
                result = sync_communications(b, s)
            st.session_state["dialogs_last_sync"] = {
                "messages": result.messages,
                "reviews": result.reviews,
                "errors": result.errors,
                "notes": result.notes,
                "by_channel": result.by_channel,
            }
            st.rerun()
    with c2:
        total_m = sum(v.get("messages", 0) for v in counts.values())
        total_r = sum(v.get("reviews", 0) for v in counts.values())
        st.caption(f"В базе: {total_m} сообщений · {total_r} отзывов")
    last = st.session_state.get("dialogs_last_sync")
    if last:
        st.caption(f"Последний sync: +{last.get('messages', 0)} сообщ. / +{last.get('reviews', 0)} отзывов")
        for err in (last.get("errors") or [])[:5]:
            st.warning(err)
        for note in (last.get("notes") or [])[:3]:
            st.info(note)


def _render_store_hub(*, kind: str) -> None:
    """Clickable store cards with brand logos."""
    s = settings()
    b = book()
    counts = b.mp_comm_counts()
    cols = st.columns(3)
    for i, ch in enumerate(COMM_CHANNELS):
        with cols[i % 3]:
            connected = _channel_connected(s, ch)
            n = counts.get(ch, {}).get("messages" if kind == "messages" else "reviews", 0)
            st.markdown(_channel_logo_html(ch, size=40), unsafe_allow_html=True)
            label = COMM_LABELS[ch]
            if connected:
                sub = f"{n} в базе · ключи подключены"
            else:
                sub = "подключите ключ"
            if st.button(
                label,
                key=f"dialogs_open_{kind}_{ch}",
                use_container_width=True,
                help=sub,
            ):
                _nav_set(view="channel", channel=ch, kind=kind)
            st.caption(sub)
    for ch, reason in COMM_UNSUPPORTED.items():
        st.caption(f"**{COMM_LABELS.get(ch, ch)}** — {reason}")


def _render_channel_messages(channel: str) -> None:
    s = settings()
    b = book()
    label = COMM_LABELS.get(channel, channel)
    connected = _channel_connected(s, channel)

    c_back, c_logo, c_title = st.columns([1, 1, 6])
    with c_back:
        if st.button("← Магазины", key=f"back_hub_msg_{channel}"):
            _nav_set(view="hub", kind="messages")
    with c_logo:
        st.markdown(_channel_logo_html(channel, size=32), unsafe_allow_html=True)
    with c_title:
        st.markdown(f"### {label}")

    if not connected:
        st.warning("Подключите ключ API в Настройках или в регистрации магазинов — затем синхронизируйте.")
        path = logo_path(channel)
        if path:
            st.image(str(path), width=64)
        return

    rows = b.mp_messages(channel, limit=200)
    threads = _threads_from_messages(rows)
    if not threads:
        st.info("Диалогов пока нет. Нажмите «Синхронизировать» выше — когда API отдаст чаты, они появятся здесь.")
        return

    st.caption(f"Переписок: {len(threads)}. Откройте диалог, чтобы прочитать сообщения.")
    for th in threads:
        tid = th["thread_id"]
        when = (th.get("created_at") or "")[:19]
        preview = (th.get("preview") or "—")[:120]
        btn = f"{when} · {th.get('author') or 'покупатель'} · {th.get('count')} сообщ."
        if st.button(btn, key=f"open_thread_{channel}_{tid}", use_container_width=True):
            _nav_set(view="thread", channel=channel, kind="messages", thread=tid)
        st.caption(preview)


def _render_thread(channel: str, thread_id: str) -> None:
    b = book()
    label = COMM_LABELS.get(channel, channel)
    c_back, c_logo, c_title = st.columns([1, 1, 6])
    with c_back:
        if st.button("← Диалоги", key=f"back_ch_{channel}_{thread_id}"):
            _nav_set(view="channel", channel=channel, kind="messages")
    with c_logo:
        st.markdown(_channel_logo_html(channel, size=32), unsafe_allow_html=True)
    with c_title:
        st.markdown(f"### {label} · переписка")
        st.caption(f"thread `{thread_id}`")

    rows = [
        r
        for r in b.mp_messages(channel, limit=300)
        if str(r.get("thread_id") or r.get("external_id") or "") == thread_id
    ]
    rows.sort(key=lambda r: (r.get("created_at") or "", r.get("id") or 0))
    if not rows:
        st.info("В этой переписке пока нет сообщений.")
        return
    for row in rows:
        when = (row.get("created_at") or row.get("synced_at") or "")[:19]
        arrow = "→ вы" if row.get("direction") == "out" else "← покупатель"
        author = row.get("author") or ""
        st.markdown(f"`{when}` **{arrow}** {html.escape(str(author))}")
        st.write(row.get("text") or "—")
        st.divider()


def _render_channel_reviews(channel: str) -> None:
    s = settings()
    b = book()
    label = COMM_LABELS.get(channel, channel)
    connected = _channel_connected(s, channel)

    c_back, c_logo, c_title = st.columns([1, 1, 6])
    with c_back:
        if st.button("← Магазины", key=f"back_hub_rev_{channel}"):
            _nav_set(view="hub", kind="reviews")
    with c_logo:
        st.markdown(_channel_logo_html(channel, size=32), unsafe_allow_html=True)
    with c_title:
        st.markdown(f"### {label} · отзывы")

    if not connected:
        st.warning("Подключите ключ API — отзывы подтянутся после синхронизации.")
        return

    rows = b.mp_reviews(channel, limit=100)
    if not rows:
        st.info("Отзывов пока нет. Синхронизируйте данные выше.")
        return
    for row in rows:
        when = (row.get("created_at") or row.get("synced_at") or "")[:19]
        stars = row.get("rating")
        star_s = f"★ {stars:.0f} · " if stars is not None else ""
        ans = "ответ есть" if row.get("answered") else "без ответа"
        st.markdown(f"`{when}` {star_s}`{row.get('sku') or '—'}` · {ans}")
        st.write(row.get("text") or "—")
        st.divider()


def page_dialogs() -> None:
    page_hero("💬", "Диалоги", "Отзывы, вопросы и шаблоны ответов по каналам продаж.")
    t_msg, t_rev, t_q, t_tpl = st.tabs(["Сообщения", "Отзывы", "Вопросы", "Шаблоны"])
    s = settings()
    b = book()
    _render_sync_bar(s, b)

    nav = _nav_get()
    view = nav.get("view", "hub")
    channel = nav.get("channel") or ""
    kind = nav.get("kind") or "messages"
    thread = nav.get("thread") or ""

    with t_msg:
        st.info(
            "Нажмите магазин — откроются его диалоги. Без ключей: «подключите ключ». "
            "Мегамаркет без API общения; eBay и Amazon не подключены."
        )
        if view == "thread" and kind == "messages" and channel and thread:
            _render_thread(channel, thread)
        elif view == "channel" and kind == "messages" and channel:
            _render_channel_messages(channel)
        else:
            _render_store_hub(kind="messages")

    with t_rev:
        st.markdown("#### Отзывы по магазинам")
        st.caption("Клик по магазину — список отзывов этого канала.")
        if view == "channel" and kind == "reviews" and channel:
            _render_channel_reviews(channel)
        else:
            _render_store_hub(kind="reviews")
        st.markdown(
            """
            | Канал | Рекомендация |
            |---|---|
            | Положительный | Поблагодарите и предложите похожий товар |
            | Нейтральный | Уточните, что улучшить |
            | Негативный | Извинитесь, предложите замену / возврат |
            """
        )

    with t_q:
        st.markdown("#### Вопросы о товаре")
        st.caption(
            "WB и Яндекс.Маркет отдают вопросы через отдельные API (feedbacks/questions и goods-questions). "
            "Держите ответы короткими: размер, совместимость, комплектация, срок доставки."
        )

    with t_tpl:
        with st.form("tpl"):
            kind_tpl = st.selectbox("Тип", ["review", "question", "message"])
            title = st.text_input("Название шаблона")
            body = st.text_area("Текст")
            if st.form_submit_button("Сохранить шаблон", type="primary") and title and body:
                b.add_reply_template(title, body, kind=kind_tpl)
                st.rerun()
        for t in b.reply_templates():
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{t['title']}** · `{t['kind']}`")
            c1.code(t["body"])
            if c2.button("Удалить", key=f"del_tpl_{t['id']}"):
                b.delete_reply_template(t["id"])
                st.rerun()
