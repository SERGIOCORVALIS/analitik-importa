"""Last-touch UTM, экспорт ПДн без секретов, self-host шрифты, метрики."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.accounts import register_user
from analitik_importa.config import get_settings
from analitik_importa.redis_store import reset_redis_for_tests
from analitik_importa.http_security import _csp
from analitik_importa.landing_api import login_from_landing, register_from_landing
from analitik_importa.observability import observe_http, prometheus_text, reset_metrics_for_tests
from analitik_importa.pd_export import export_user_personal_data
from analitik_importa.privacy import active_consents
from analitik_importa.storage import Book

ROOT = Path(__file__).resolve().parents[1]


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def test_register_saves_last_touch_without_overwriting_first(tmp_path: Path) -> None:
    book = Book(tmp_path / "utm-last.sqlite3")
    result = register_from_landing(
        book,
        email="last@example.com",
        password="secret1234",
        password2="secret1234",
        consents=_consents(),
        utm={"utm_source": "yandex", "utm_medium": "cpc", "utm_campaign": "spring"},
        last_utm={"utm_source": "telegram", "utm_medium": "social", "utm_campaign": "retarget"},
    )
    user = book.get_user(int(result["user_id"]))
    assert user is not None
    assert user["utm_source"] == "yandex"
    assert user["utm_campaign"] == "spring"
    assert user["utm_last_source"] == "telegram"
    assert user["utm_last_campaign"] == "retarget"


def test_login_updates_last_touch_only(tmp_path: Path) -> None:
    book = Book(tmp_path / "utm-login.sqlite3")
    created = register_from_landing(
        book,
        email="login-utm@example.com",
        password="secret1234",
        password2="secret1234",
        consents=_consents(),
        utm={"utm_source": "yandex", "utm_campaign": "spring"},
    )
    login_from_landing(
        book,
        email="login-utm@example.com",
        password="secret1234",
        last_utm={"utm_source": "vk", "utm_campaign": "june"},
    )
    user = book.get_user(int(created["user_id"]))
    assert user is not None
    assert user["utm_source"] == "yandex"
    assert user["utm_last_source"] == "vk"
    assert user["utm_last_campaign"] == "june"


def test_personal_data_export_omits_secrets(tmp_path: Path) -> None:
    book = Book(tmp_path / "export.sqlite3")
    user = register_user(
        book,
        email="export@example.com",
        password="secret1234",
        accepted_consents=_consents(),
    )
    uid = int(user["id"])
    scoped = book.for_user(uid)
    scoped.add_shop(
        "Ozon кабинет",
        "ozon",
        credentials={"client_id": "123", "api_key": "super-secret-key"},
    )
    payload = export_user_personal_data(book, uid)
    blob = str(payload)
    assert payload["user"]["email"] == "export@example.com"
    assert "password_hash" not in payload["user"]
    assert "super-secret-key" not in blob
    assert "credentials" not in blob
    assert payload["shops"][0]["name"] == "Ozon кабинет"
    assert payload["consents"]


def test_csp_and_landing_fonts_are_self_hosted() -> None:
    csp = _csp()
    assert "fonts.googleapis.com" not in csp
    assert "fonts.gstatic.com" not in csp
    html = (ROOT / "landing" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "landing" / "fonts.css").read_text(encoding="utf-8")
    assert "fonts.googleapis.com" not in html
    assert "fonts.css" in html
    assert "fonts.gstatic.com" not in css
    assert "url(fonts/" in css
    woff = list((ROOT / "landing" / "fonts").glob("*.woff2"))
    assert len(woff) >= 4
    cabinet_css = (ROOT / "src" / "analitik_importa" / "ui" / "common.py").read_text(encoding="utf-8")
    assert "fonts.googleapis.com" not in cabinet_css
    html = (ROOT / "landing" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "landing" / "app.js").read_text(encoding="utf-8")
    assert "smtp_ready" in js
    assert "SMTP не настроен" in html
    assert "SMTP не настроен" in js


def test_prometheus_includes_latency_histogram(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "")
    get_settings.cache_clear()
    reset_redis_for_tests()
    reset_metrics_for_tests()
    observe_http(route="/health/live", status=200, latency_ms=12.5, request_id="abc")
    text = prometheus_text()
    assert "analitik_http_latency_ms_count" in text
    assert "analitik_http_latency_ms_sum" in text
    assert 'analitik_http_latency_ms_bucket{le="50"} 1' in text
    assert 'analitik_http_latency_ms_bucket{le="+Inf"} 1' in text
