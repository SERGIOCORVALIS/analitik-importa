"""CORS allowlist, health, запрет wildcard origin."""

from __future__ import annotations

from analitik_importa.http_security import cors_allowlist, resolve_cors_origin


def test_cors_rejects_unknown_origin() -> None:
    allowed = cors_allowlist(
        public_landing_url="http://127.0.0.1:8501/",
        dashboard_url="http://127.0.0.1:8502",
    )
    assert resolve_cors_origin("https://evil.example", allowed) is None
    assert resolve_cors_origin("http://127.0.0.1:8501", allowed) == "http://127.0.0.1:8501"


def test_cors_allowlist_never_star() -> None:
    allowed = cors_allowlist(public_landing_url="https://analitik.example/")
    assert "*" not in allowed
