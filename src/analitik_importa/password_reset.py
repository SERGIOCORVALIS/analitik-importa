"""Сброс пароля: одноразовый токен, TTL, без раскрытия существования email."""

from __future__ import annotations

import os
from datetime import timedelta
from email.message import EmailMessage
from typing import Any
from urllib.parse import quote

from analitik_importa.accounts import (
    MIN_PASSWORD_LENGTH,
    _iso,
    _now,
    hash_password,
    hash_session_token,
    new_session_token,
)
from analitik_importa.support_mail import _smtp_settings, deliver_smtp, support_email

RESET_TTL_MINUTES = 60
RESET_PUBLIC_MESSAGE = (
    "Если аккаунт с таким email существует, мы отправили ссылку для сброса пароля."
)
RESET_PUBLIC_MESSAGE_NO_SMTP = (
    "Если аккаунт с таким email существует, запрос на сброс принят. "
    "Письмо не отправлено: SMTP не настроен."
)


def smtp_reset_configured() -> bool:
    smtp = _smtp_settings()
    return bool(smtp["host"] and smtp["from_addr"])


def reset_public_message() -> str:
    """Один ответ для всех email. Без SMTP нельзя утверждать, что письмо ушло."""
    if smtp_reset_configured():
        return RESET_PUBLIC_MESSAGE
    return RESET_PUBLIC_MESSAGE_NO_SMTP


def request_password_reset(book: Any, email: str) -> dict[str, Any]:
    """Всегда одинаковый ответ. Токен в письме; без SMTP — queued, без утечки email."""
    email_n = (email or "").strip().lower()
    user = book.get_user_by_email(email_n) if email_n and "@" in email_n else None
    mail: dict[str, Any] = {"ok": False, "queued": True, "detail": "noop"}
    if user:
        token = new_session_token()
        expires = _iso(_now() + timedelta(minutes=RESET_TTL_MINUTES))
        book.create_password_reset(int(user["id"]), hash_session_token(token), expires)
        mail = _send_reset_email(to_addr=str(user["email"]), token=token)
    return {"ok": True, "message": reset_public_message(), "mail": mail}


def confirm_password_reset(
    book: Any,
    *,
    token: str,
    password: str,
    password2: str,
) -> dict[str, Any]:
    raw = (token or "").strip()
    if not raw:
        raise ValueError("Ссылка сброса недействительна.")
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Пароль не короче {MIN_PASSWORD_LENGTH} символов.")
    if password != password2:
        raise ValueError("Пароли не совпадают.")
    row = book.consume_password_reset(hash_session_token(raw))
    if not row:
        raise ValueError("Ссылка сброса устарела или уже использована.")
    uid = int(row["user_id"])
    book.update_user_password(uid, hash_password(password))
    from analitik_importa.landing_api import revoke_user_sessions

    revoke_user_sessions(book, uid)
    return {"ok": True, "user_id": uid}


def _reset_link(token: str) -> str:
    base = (os.environ.get("PUBLIC_LANDING_URL") or "http://127.0.0.1:8501/").strip()
    if not base.endswith("/"):
        base += "/"
    return f"{base}?reset={quote(token, safe='')}"


def _send_reset_email(*, to_addr: str, token: str) -> dict[str, Any]:
    smtp = _smtp_settings()
    link = _reset_link(token)
    if not smtp["host"] or not smtp["from_addr"]:
        return {
            "ok": False,
            "queued": True,
            "detail": "SMTP не настроен — токен создан, письмо не отправлено.",
        }
    msg = EmailMessage()
    msg["Subject"] = "Сброс пароля — Аналитик Импорта"
    msg["From"] = smtp["from_addr"]
    msg["To"] = to_addr
    msg.set_content(
        "Чтобы задать новый пароль, откройте ссылку (действует 60 минут, один раз):\n\n"
        f"{link}\n\n"
        "Если вы не запрашивали сброс, просто проигнорируйте письмо.\n"
        f"Поддержка: {support_email()}\n"
    )
    try:
        deliver_smtp(msg)
        return {"ok": True, "queued": False, "detail": "Письмо отправлено"}
    except Exception:
        return {
            "ok": False,
            "queued": True,
            "detail": "Не удалось отправить письмо. Попробуйте позже.",
        }
