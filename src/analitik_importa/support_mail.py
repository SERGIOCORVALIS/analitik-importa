"""Отправка сообщений чата поддержки на почту сотрудника."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from typing import Any

DEFAULT_SUPPORT_EMAIL = "support@analitik-importa.ru"


def support_email() -> str:
    return (
        (os.environ.get("SUPPORT_EMAIL") or "").strip()
        or (os.environ.get("LANDING_SUPPORT_EMAIL") or "").strip()
        or DEFAULT_SUPPORT_EMAIL
    )


def support_staff_key() -> str:
    return (os.environ.get("SUPPORT_STAFF_KEY") or "").strip()


def _smtp_settings() -> dict[str, Any]:
    return {
        "host": (os.environ.get("SMTP_HOST") or "").strip(),
        "port": int(os.environ.get("SMTP_PORT") or "587"),
        "user": (os.environ.get("SMTP_USER") or "").strip(),
        "password": (os.environ.get("SMTP_PASSWORD") or "").strip(),
        "from_addr": (os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or "").strip(),
        "use_tls": (os.environ.get("SMTP_TLS") or "true").strip().lower() in ("1", "true", "yes"),
    }


def deliver_smtp(msg: EmailMessage) -> None:
    """Отправить письмо. Порт 465 — SMTP_SSL (REG.RU), иначе SMTP и STARTTLS при SMTP_TLS."""
    smtp = _smtp_settings()
    host = str(smtp["host"])
    port = int(smtp["port"])
    timeout = 20
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=timeout) as server:
            if smtp["user"] and smtp["password"]:
                server.login(smtp["user"], smtp["password"])
            server.send_message(msg)
        return
    with smtplib.SMTP(host, port, timeout=timeout) as server:
        if smtp["use_tls"]:
            server.starttls()
        if smtp["user"] and smtp["password"]:
            server.login(smtp["user"], smtp["password"])
        server.send_message(msg)


def send_support_email(
    *,
    user_email: str,
    user_id: int,
    body: str,
    to_addr: str | None = None,
) -> dict[str, Any]:
    """Отправить письмо сотруднику. Без SMTP — помечаем как queued (не падаем)."""
    dest = (to_addr or support_email()).strip()
    smtp = _smtp_settings()
    subject = f"[Analitik Importa] Чат поддержки · user#{user_id} · {user_email}"
    text = (
        f"Сообщение из кабинета Analitik Importa\n"
        f"user_id: {user_id}\n"
        f"email: {user_email}\n\n"
        f"{body}\n\n"
        f"— Ответьте в кабинете (Помощь → ответ сотрудника) или по email клиенту.\n"
    )
    if not smtp["host"] or not smtp["from_addr"]:
        return {
            "ok": False,
            "queued": True,
            "to": dest,
            "detail": "SMTP не настроен — сообщение сохранено в чате; письмо не отправлено.",
        }
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp["from_addr"]
    msg["To"] = dest
    if user_email:
        msg["Reply-To"] = user_email
    msg.set_content(text)
    try:
        deliver_smtp(msg)
        return {"ok": True, "queued": False, "to": dest, "detail": f"Отправлено на {dest}"}
    except Exception as exc:  # noqa: BLE001 — surface to UI
        return {
            "ok": False,
            "queued": True,
            "to": dest,
            "detail": f"Ошибка SMTP: {exc}. Сообщение сохранено в чате.",
        }
