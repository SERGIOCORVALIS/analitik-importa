"""HttpOnly cookie сессии кабинета (общее имя для витрины и кабинета)."""

from __future__ import annotations

import os

from analitik_importa.http_security import is_production

COOKIE_NAME = "ai_session"
SESSION_MAX_AGE_SEC = 30 * 24 * 3600


def cookie_domain_attr() -> str:
    """Пусто локально. В prod: ``COOKIE_DOMAIN=.analitik-importa.ru`` для витрины и ``app.``."""
    raw = (os.environ.get("COOKIE_DOMAIN") or "").strip().lower()
    if not raw or raw in {"localhost", "127.0.0.1"}:
        return ""
    host = raw[1:] if raw.startswith(".") else raw
    if not host or "/" in host or ":" in host:
        return ""
    return f"Domain=.{host}"


def _cookie_parts(name: str, value: str, *, max_age: int, httponly: bool) -> list[str]:
    parts = [
        f"{name}={value}",
        "Path=/",
        "SameSite=Lax",
        f"Max-Age={int(max_age)}",
    ]
    if httponly:
        parts.append("HttpOnly")
    domain = cookie_domain_attr()
    if domain:
        parts.append(domain)
    if is_production():
        parts.append("Secure")
    return parts


def session_cookie_header(token: str, *, max_age: int = SESSION_MAX_AGE_SEC) -> str:
    return "; ".join(_cookie_parts(COOKIE_NAME, token, max_age=max_age, httponly=True))


def token_from_cookie_header(raw: str) -> str:
    for part in (raw or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE_NAME:
            return value.strip()
    return ""


def clear_session_cookie_header() -> str:
    return "; ".join(_cookie_parts(COOKIE_NAME, "", max_age=0, httponly=True))
