"""Заголовки и CORS для публичной витрины / auth API."""

from __future__ import annotations

import os
from typing import Iterable
from urllib.parse import urlparse


def _csp() -> str:
    metrika = (os.environ.get("YANDEX_METRIKA_ID") or "").strip()
    script = "script-src 'self'"
    img = "img-src 'self' data:"
    connect = "connect-src 'self'"
    if metrika:
        script += " https://mc.yandex.ru https://mc.yandex.com"
        img += " https://mc.yandex.ru"
        connect += " https://mc.yandex.ru"
    return (
        "default-src 'self'; "
        f"{script}; "
        "style-src 'self' 'unsafe-inline'; "
        f"{img}; "
        "font-src 'self'; "
        f"{connect}; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )


SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    ("Cache-Control", "no-store"),
)


def app_env() -> str:
    return (os.environ.get("APP_ENV") or os.environ.get("ANALITIK_ENV") or "dev").strip().lower()


def is_production() -> bool:
    return app_env() in {"prod", "production", "stage", "staging"}


def _origin_of(url: str) -> str | None:
    raw = (url or "").strip()
    if not raw:
        return None
    parsed = urlparse(raw)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


def cors_allowlist(
    *,
    public_landing_url: str = "",
    dashboard_url: str = "",
    extra: str = "",
) -> frozenset[str]:
    origins: set[str] = set()
    for item in (public_landing_url, dashboard_url):
        origin = _origin_of(item)
        if origin:
            origins.add(origin)
    for part in (extra or "").split(","):
        origin = _origin_of(part.strip()) or (part.strip() if part.strip().startswith("http") else "")
        if origin:
            origins.add(origin.rstrip("/"))
    if not is_production():
        origins.update(
            {
                "http://127.0.0.1:8501",
                "http://localhost:8501",
                "http://127.0.0.1:8502",
                "http://localhost:8502",
            }
        )
    return frozenset(origins)


def resolve_cors_origin(request_origin: str | None, allowlist: Iterable[str]) -> str | None:
    origin = (request_origin or "").strip()
    if not origin:
        return None
    allowed = set(allowlist)
    if origin in allowed:
        return origin
    return None


def apply_security_headers(handler: object, *, cors_origin: str | None) -> None:
    send = getattr(handler, "send_header")
    for key, value in SECURITY_HEADERS:
        send(key, value)
    send("Content-Security-Policy", _csp())
    if is_production():
        send("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if cors_origin:
        send("Access-Control-Allow-Origin", cors_origin)
        send("Vary", "Origin")
        send("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        send("Access-Control-Allow-Headers", "Content-Type, X-CSRF-Token")
        send("Access-Control-Max-Age", "600")
