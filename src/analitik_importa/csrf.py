"""CSRF для cookie-auth витрины: double-submit cookie + заголовок."""

from __future__ import annotations

import hmac
import secrets

from analitik_importa.session_cookie import cookie_domain_attr
from analitik_importa.http_security import is_production

CSRF_COOKIE = "ai_csrf"
CSRF_HEADER = "X-CSRF-Token"


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_cookie_header(token: str) -> str:
    parts = [
        f"{CSRF_COOKIE}={token}",
        "Path=/",
        "SameSite=Lax",
        "Max-Age=86400",
    ]
    domain = cookie_domain_attr()
    if domain:
        parts.append(domain)
    if is_production():
        parts.append("Secure")
    return "; ".join(parts)


def csrf_tokens_match(provided: str, expected: str) -> bool:
    left = (provided or "").strip().encode("utf-8")
    right = (expected or "").strip().encode("utf-8")
    if not left or not right or len(left) != len(right):
        if right:
            hmac.compare_digest(right, right)
        return False
    return hmac.compare_digest(left, right)
