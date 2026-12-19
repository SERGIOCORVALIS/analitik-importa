"""PostgreSQL dialect, CSRF, staff role, webhook acquiring, SEO, metrics."""

from __future__ import annotations

import json
import os
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from analitik_importa.billing_acquiring import apply_verified_webhook
from analitik_importa.csrf import csrf_tokens_match, new_csrf_token
from analitik_importa.db import parse_database_url
from analitik_importa.observability import prometheus_text, reset_metrics_for_tests
from analitik_importa.sql_compat import adapt_sql, sqlite_schema_to_postgres
from analitik_importa.staff_access import promote_configured_staff, user_is_staff
from analitik_importa.storage import SCHEMA, Book
from analitik_importa.accounts import register_user
from analitik_importa.privacy import active_consents

ROOT = Path(__file__).resolve().parents[1]


def test_adapt_sql_placeholders_and_ignore() -> None:
    sql = adapt_sql("INSERT OR IGNORE INTO site_pages (user_id, key) VALUES (?, ?)", dialect="postgresql", args=(0, "seo"))
    assert "%s" in sql
    assert "ON CONFLICT DO NOTHING" in sql
    named = adapt_sql("INSERT INTO t (a) VALUES (:a)", dialect="postgresql", args={"a": 1})
    assert "%(a)s" in named


def test_postgres_schema_uses_serial_and_numeric() -> None:
    pg = sqlite_schema_to_postgres(SCHEMA)
    assert "BIGSERIAL PRIMARY KEY" in pg
    assert "AUTOINCREMENT" not in pg
    assert "NUMERIC(14,2)" in pg
    assert "COLLATE NOCASE" not in pg


def test_csrf_tokens() -> None:
    token = new_csrf_token()
    assert csrf_tokens_match(token, token) is True
    assert csrf_tokens_match("nope", token) is False


def test_staff_role_from_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    book = Book(tmp_path / "staff-role.sqlite3")
    user = register_user(
        book,
        email="staffer@example.com",
        password="secret1234",
        accepted_consents={c.key: True for c in active_consents()},
        ip_address="127.0.0.1",
    )
    monkeypatch.setenv("STAFF_EMAILS", "staffer@example.com")
    promote_configured_staff(book)
    refreshed = book.get_user(int(user["id"]))
    assert user_is_staff(refreshed) is True


def test_webhook_requires_matching_amount_and_success() -> None:
    pay = {
        "public_id": "AI-1",
        "plan_id": "starter",
        "amount_rub": 1990.0,
        "status": "pending",
        "meta": {},
    }
    pending = apply_verified_webhook(pay, {"status": "pending", "metadata": {"public_id": "AI-1"}, "amount": {"value": "1990.00"}})
    assert pending.payment["status"] == "pending"
    paid = apply_verified_webhook(
        pay,
        {"id": "pay_1", "status": "succeeded", "metadata": {"public_id": "AI-1"}, "amount": {"value": "1990.00"}},
    )
    assert paid.payment["status"] == "paid"
    assert paid.activated and paid.activated["plan_id"] == "starter"
    with pytest.raises(ValueError, match="Сумма"):
        apply_verified_webhook(
            pay,
            {"status": "succeeded", "metadata": {"public_id": "AI-1"}, "amount": {"value": "1.00"}},
        )


def test_login_without_csrf_is_forbidden(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "csrf.sqlite3"
    monkeypatch.setenv("ANALITIK_DB", str(db))
    monkeypatch.setenv("DATABASE_URL", "")
    from analitik_importa.config import get_settings
    import importlib.util

    get_settings.cache_clear()
    Book(db)
    spec = importlib.util.spec_from_file_location("landing_server", ROOT / "scripts" / "landing_server.py")
    assert spec and spec.loader
    landing = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(landing)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), landing.LandingHandler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = httpd.server_address[:2]
        conn = HTTPConnection(host, port, timeout=10)
        conn.request(
            "POST",
            "/api/login",
            body=json.dumps({"email": "a@b.co", "password": "secret1234"}),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        assert response.status == 403
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_metrics_and_seo_assets() -> None:
    reset_metrics_for_tests()
    text = prometheus_text()
    assert "analitik_http_requests_total" in text
    assert "analitik_process_uptime_seconds" in text
    assert "analitik_process_time_seconds" not in text
    uptime_line = next(line for line in text.splitlines() if line.startswith("analitik_process_uptime_seconds "))
    uptime = float(uptime_line.split()[1])
    assert 0.0 <= uptime < 24 * 3600
    html = (ROOT / "landing" / "index.html").read_text(encoding="utf-8")
    assert 'rel="canonical"' in html
    assert "og:title" in html
    assert 'id="cookieBanner"' in html
    robots = (ROOT / "landing" / "robots.txt").read_text(encoding="utf-8")
    assert "Sitemap:" in robots
    js = (ROOT / "landing" / "app.js").read_text(encoding="utf-8")
    assert "/api/csrf" in js
    assert "mc.yandex.ru/metrika/tag.js" in js


@pytest.mark.integration
def test_postgres_book_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    url = (os.environ.get("TEST_DATABASE_URL") or "").strip()
    if not url:
        pytest.skip("TEST_DATABASE_URL не задан")
    monkeypatch.setenv("DATABASE_URL", url)
    from analitik_importa.config import get_settings
    from analitik_importa.sql_compat import reset_postgres_pool_for_tests

    get_settings.cache_clear()
    reset_postgres_pool_for_tests()
    cfg = parse_database_url()
    assert cfg.dialect == "postgresql"
    book = Book()
    email = "pg-roundtrip@example.com"
    existing = book.get_user_by_email(email)
    if existing:
        book.delete_user_and_data(int(existing["id"]))
    user = register_user(
        book,
        email=email,
        password="secret1234",
        accepted_consents={c.key: True for c in active_consents()},
        ip_address="127.0.0.1",
    )
    uid = int(user["id"])
    assert book.get_user(uid)["email"] == email
    scoped = book.for_user(uid)
    scoped.add_shop(
        "PG Ozon",
        "ozon",
        credentials={"ozon_client_id": "1", "ozon_api_key": "k"},
        status="connected",
        user_id=uid,
    )
    scoped.upsert_tenant_settings({"TAX_MODE": "npd"})
    assert scoped.shops(channel="ozon")[0]["name"] == "PG Ozon"
    assert scoped.tenant_settings_map().get("TAX_MODE") == "npd"
    book.delete_user_and_data(uid)
    reset_postgres_pool_for_tests()
