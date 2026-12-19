"""Боевой домен, cookie Domain и почта поддержки."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.csrf import csrf_cookie_header
from analitik_importa.privacy import DOCUMENT_VERSION, OPERATOR_EMAIL, document
from analitik_importa.session_cookie import cookie_domain_attr, session_cookie_header
from analitik_importa.support_mail import DEFAULT_SUPPORT_EMAIL, support_email

ROOT = Path(__file__).resolve().parents[1]


def test_support_email_defaults_to_public_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SUPPORT_EMAIL", raising=False)
    monkeypatch.delenv("LANDING_SUPPORT_EMAIL", raising=False)
    assert DEFAULT_SUPPORT_EMAIL == "support@analitik-importa.ru"
    assert support_email() == "support@analitik-importa.ru"


def test_cookie_domain_shared_across_apex_and_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COOKIE_DOMAIN", ".analitik-importa.ru")
    monkeypatch.setenv("APP_ENV", "prod")
    assert cookie_domain_attr() == "Domain=.analitik-importa.ru"
    header = session_cookie_header("tok")
    assert "Domain=.analitik-importa.ru" in header
    assert "Secure" in header
    csrf = csrf_cookie_header("csrf")
    assert "Domain=.analitik-importa.ru" in csrf
    assert "Secure" in csrf


def test_local_cookie_stays_host_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("COOKIE_DOMAIN", raising=False)
    monkeypatch.setenv("APP_ENV", "dev")
    header = session_cookie_header("tok")
    assert "Domain=" not in header
    assert "Secure" not in header


def test_landing_seo_and_support_use_public_domain() -> None:
    html = (ROOT / "landing" / "index.html").read_text(encoding="utf-8")
    sitemap = (ROOT / "landing" / "sitemap.xml").read_text(encoding="utf-8")
    legal = (ROOT / "landing" / "legal-content.js").read_text(encoding="utf-8")
    js = (ROOT / "landing" / "app.js").read_text(encoding="utf-8")
    assert "https://analitik-importa.ru/" in html
    assert "https://analitik-importa.ru/" in sitemap
    assert "mailto:support@analitik-importa.ru" in html
    assert "analitik-importa.local" not in html
    assert 'OPERATOR_EMAIL = "support@analitik-importa.ru"' in legal
    assert f'DOCUMENT_VERSION = "{DOCUMENT_VERSION}"' in legal
    assert "support_email" in js
    assert OPERATOR_EMAIL == "support@analitik-importa.ru"
    assert "support@analitik-importa.ru" in document("privacy_policy")["body"]


def test_prod_caddy_and_compose_bind_domain() -> None:
    caddy = (ROOT / "deploy" / "Caddyfile.prod").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "analitik-importa.ru" in caddy
    assert "app.analitik-importa.ru" in caddy
    assert "COOKIE_DOMAIN: .analitik-importa.ru" in compose
    assert "https://analitik-importa.ru/" in compose
