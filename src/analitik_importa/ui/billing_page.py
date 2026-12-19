"""Оплата тарифа: ЮKassa при ключах, иначе явно помеченная демо-оплата вне prod."""

from __future__ import annotations

import streamlit as st

from analitik_importa.accounts import PLANS, PAID_PLAN_IDS, _iso, _now
from analitik_importa.billing import (
    billing_stub_allowed,
    new_order_id,
    payment_expires_at,
    plan_amount_rub,
    qr_svg,
    seconds_left,
    settle_payment_stub,
    sbp_payload,
    validate_card,
)
from analitik_importa.billing_acquiring import acquiring_configured, create_acquiring_payment
from analitik_importa.ui import nav
from analitik_importa.ui.account import SESSION_USER_KEY, is_demo_mode, require_cabinet_access
from analitik_importa.ui.common import book, fmt_rub, page_hero


def page_billing() -> None:
    live = acquiring_configured()
    page_hero(
        "💳",
        "Оплата подписки",
        "Оплата через ЮKassa." if live else "СБП (QR) или банковская карта. Живой эквайер не подключён.",
    )
    st.caption(
        "Это раздел оплаты, не «Помощь». Чат и справка — иконка 💬 или пункт «Помощь и чат». "
        "Карточный PAN на наш сервер не принимается, пока эквайер не подключён."
    )

    uid = require_cabinet_access(require_plan=False)
    if is_demo_mode():
        st.warning("В демо-режиме оплата недоступна. Зарегистрируйтесь для выбора тарифа.")
        st.page_link(nav.page("account"), label="К аккаунту")
        return

    if not live and not billing_stub_allowed():
        st.warning(
            "Живой эквайер не настроен (YOOKASSA_SHOP_ID / YOOKASSA_SECRET_KEY). "
            "Демо-оплата в этом окружении выключена — тариф сам не активируется."
        )
        return

    plan_id = st.selectbox(
        "Тариф",
        options=list(PAID_PLAN_IDS),
        format_func=lambda p: f"{PLANS[p]['name']} — {PLANS[p]['price_rub']} ₽ / мес",
    )
    amount = plan_amount_rub(plan_id)
    st.markdown(f"**К оплате:** {fmt_rub(amount)}")

    method = st.radio("Способ оплаты", ["sbp_qr", "card"], format_func=lambda m: "QR СБП" if m == "sbp_qr" else "Банковская карта")

    st.markdown("### Оплатить")
    if st.button("Создать платёж", type="primary"):
        now = _now()
        public_id = new_order_id()
        expires = payment_expires_at(method, now=now)  # type: ignore[arg-type]
        payload = sbp_payload(order_id=public_id, amount_rub=amount) if method == "sbp_qr" else ""
        meta: dict = {}
        if live:
            created = create_acquiring_payment(
                public_id=public_id,
                amount_rub=amount,
                description=f"Подписка {plan_id} {public_id}",
            )
            payload = created.get("confirmation_url") or payload
            meta = {
                "provider": "yookassa",
                "provider_payment_id": created.get("provider_payment_id"),
                "confirmation_url": created.get("confirmation_url"),
            }
        book().create_payment_row(
            {
                "public_id": public_id,
                "user_id": uid,
                "plan_id": plan_id,
                "amount_rub": amount,
                "method": method,
                "status": "pending",
                "payload": payload,
                "meta": meta,
                "created_at": _iso(now),
                "updated_at": _iso(now),
                "expires_at": _iso(expires),
                "paid_at": None,
            }
        )
        st.session_state["billing_order"] = public_id
        st.rerun()

    order_id = st.session_state.get("billing_order")
    if order_id:
        pay = book().get_payment_by_public_id(str(order_id))
        if not pay or (uid is not None and pay.get("user_id") not in (None, uid)):
            st.error("Платёж не найден")
        else:
            st.caption(
                f"Текущий заказ **{pay['public_id']}** · статус `{pay['status']}` · до {pay.get('expires_at')}"
            )
            if pay["status"] == "paid":
                st.success("Оплачено. Тариф активирован.")
                st.session_state["subscribe_banner"] = False
            elif live:
                url = str((pay.get("meta") or {}).get("confirmation_url") or pay.get("payload") or "")
                st.info("Оплата проходит на стороне ЮKassa. Тариф активируется только после webhook.")
                if url:
                    st.link_button("Перейти к оплате", url, type="primary")
                st.caption("После оплаты обновите страницу. Статус pending значит, что банк ещё не подтвердил платёж.")
            elif pay["method"] == "sbp_qr":
                left = seconds_left(pay.get("expires_at"))
                st.markdown(f"Оплатите по QR. Осталось **{left // 60:02d}:{left % 60:02d}**.")
                svg = qr_svg(pay.get("payload") or pay["public_id"])
                st.markdown(
                    f'<div style="background:#fff;padding:12px;display:inline-block;border-radius:12px">{svg}</div>',
                    unsafe_allow_html=True,
                )
                st.code(pay.get("payload") or "", language=None)
                if st.button("Симулировать успешную оплату СБП"):
                    result = settle_payment_stub(pay, force=True)
                    _apply_settle(result)
                    st.rerun()
            else:
                with st.form("card_pay"):
                    number = st.text_input("Номер карты")
                    expiry = st.text_input("Срок (ММ/ГГ)")
                    cvv = st.text_input("CVV", type="password")
                    go = st.form_submit_button("Оплатить (заглушка)")
                if go:
                    card = validate_card(number, expiry, cvv)
                    if not card.ok:
                        for e in card.errors:
                            st.error(e)
                    else:
                        try:
                            result = settle_payment_stub(pay, card=card)
                            _apply_settle(result)
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))

    st.divider()
    st.markdown("### История платежей и квитанции")
    from analitik_importa.billing_receipt import receipt_filename, receipt_text

    rows = book().list_payments_for_user(int(uid), limit=50)
    if not rows:
        st.caption("Платежей пока нет.")
        return
    user = book().get_user(int(uid)) or {}
    email = str(user.get("email") or "")
    table = []
    for r in rows:
        table.append(
            {
                "Заказ": r.get("public_id"),
                "Тариф": r.get("plan_id"),
                "Сумма ₽": r.get("amount_rub"),
                "Способ": r.get("method"),
                "Статус": r.get("status"),
                "Создан": r.get("created_at"),
                "Оплачен": r.get("paid_at") or "—",
            }
        )
    st.dataframe(table, hide_index=True, width="stretch")
    for r in rows:
        if r.get("status") != "paid":
            continue
        st.download_button(
            f"Квитанция {r.get('public_id')}",
            data=receipt_text(r, email=email),
            file_name=receipt_filename(r),
            mime="text/plain",
            key=f"rcpt_{r.get('public_id')}",
        )


def _apply_settle(result) -> None:
    pay = result.payment
    book().update_payment_row(
        pay["public_id"],
        status=pay["status"],
        updated_at=pay.get("updated_at"),
        paid_at=pay.get("paid_at"),
        meta=pay.get("meta") or {},
    )
    if result.activated and pay.get("user_id"):
        book().update_user_plan(
            int(pay["user_id"]),
            result.activated["plan_id"],
            result.activated["plan_expires_at"],
            is_active=1,
        )
        st.session_state["subscribe_banner"] = False
        st.session_state[SESSION_USER_KEY] = int(pay["user_id"])
