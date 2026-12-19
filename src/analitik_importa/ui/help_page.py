"""Помощь и чат с поддержкой — сообщения уходят на SUPPORT_EMAIL."""

from __future__ import annotations

import streamlit as st

from analitik_importa.staff_access import promote_configured_staff, record_staff_reply, user_is_staff
from analitik_importa.support_mail import send_support_email, support_email
from analitik_importa.ui import nav
from analitik_importa.ui.account import is_demo_mode, require_cabinet_access
from analitik_importa.ui.common import book, page_hero, settings


def page_help() -> None:
    page_hero(
        "💬",
        "Помощь и чат",
        "Сообщения сохраняются в кабинете и отправляются сотруднику на почту. Не страница оплаты.",
    )
    st.caption(
        "Справка: каналы и ключи — «Каналы» / «Регистрация магазинов»; тариф — «Оплата»; "
        "вход и 152-ФЗ — «Аккаунт»."
    )

    uid = require_cabinet_access(require_plan=False)

    dest = (settings().support_email or support_email()).strip()
    st.info(f"Почта поддержки: **{dest}**")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.page_link(nav.page("account"), label="Аккаунт", icon=":material/person:")
    with c2:
        st.page_link(nav.page("channels"), label="Каналы", icon=":material/add_link:")
    with c3:
        st.page_link(nav.page("billing"), label="Оплата", icon=":material/payments:")

    st.divider()
    st.markdown("### Чат с поддержкой")

    if is_demo_mode() or uid is None:
        st.warning("В демо чат не сохраняется и письма не отправляются.")
        return

    promote_configured_staff(book())
    user = book().get_user(uid) or {}
    user_email = str(user.get("email") or "")

    history_key = f"help_chat_cache_{uid}"
    if history_key not in st.session_state:
        st.session_state[history_key] = book().list_support_messages(uid)

    for msg in st.session_state[history_key]:
        role = "user" if msg.get("direction") == "user" else "assistant"
        with st.chat_message(role):
            who = "Вы" if role == "user" else "Поддержка"
            st.caption(f"{who} · {msg.get('created_at') or ''}")
            st.write(msg.get("body") or "")

    prompt = st.chat_input("Напишите вопрос поддержке…")
    if prompt:
        mail = send_support_email(user_email=user_email, user_id=int(uid), body=prompt, to_addr=dest)
        mid = book().add_support_message(
            int(uid),
            direction="user",
            body=prompt,
            email_sent=bool(mail.get("ok")),
            meta={"mail": mail},
        )
        st.session_state[history_key] = book().list_support_messages(uid)
        with st.chat_message("user"):
            st.write(prompt)
        with st.chat_message("assistant"):
            if mail.get("ok"):
                st.success(f"Отправлено на {mail.get('to')}. Ответ появится в этом чате.")
            else:
                st.warning(mail.get("detail") or "Сообщение сохранено; письмо не ушло (проверьте SMTP).")
        _ = mid
        st.rerun()

    if not user_is_staff(user):
        return

    st.divider()
    st.markdown("### Очередь поддержки (роль staff)")
    st.caption("Ответ пишется в чат выбранного клиента. Ключ SUPPORT_STAFF_KEY больше не используется.")
    inbox = book().list_support_inbox(limit=50)
    if not inbox:
        st.caption("Обращений пока нет.")
        return
    labels = {
        int(row["user_id"]): f"user_id {row['user_id']} · {row.get('n')} сообщ. · {row.get('last_at')}"
        for row in inbox
    }
    target = st.selectbox("Клиент", options=list(labels), format_func=lambda i: labels[i])
    thread = book().list_support_messages(int(target))
    for msg in thread[-20:]:
        who = "Клиент" if msg.get("direction") == "user" else "Поддержка"
        st.caption(f"{who} · {msg.get('created_at') or ''}")
        st.write(msg.get("body") or "")
    reply = st.text_area("Текст ответа клиенту", key="staff_reply_body")
    if st.button("Отправить ответ в чат клиента", key="staff_reply_btn"):
        if not (reply or "").strip():
            record_staff_reply(book(), user_id=int(target), ok=False, actor_id=int(uid))
            st.error("Пустой ответ.")
        else:
            book().add_support_message(int(target), direction="staff", body=reply.strip())
            record_staff_reply(book(), user_id=int(target), ok=True, actor_id=int(uid))
            st.success("Ответ добавлен в чат клиента.")
            st.rerun()
