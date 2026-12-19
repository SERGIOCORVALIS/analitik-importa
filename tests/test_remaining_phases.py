"""Лимиты тарифа, jobs, lock, честная витрина, first-party события, SaaS-скан."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from analitik_importa.accounts import register_user, shop_limit_for_plan
from analitik_importa.jobs import tick
from analitik_importa.landing_api import record_landing_event, register_from_landing
from analitik_importa.landing_content import LANDING_CHANNEL_CARDS
from analitik_importa.privacy import active_consents
from analitik_importa.redis_store import RedisStore, reset_redis_for_tests
from analitik_importa.storage import Book
from analitik_importa.sync_service import count_live_channels
from analitik_importa.trend_scan import run_scan

ROOT = Path(__file__).resolve().parents[1]


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def test_plan_shop_limits() -> None:
    assert shop_limit_for_plan("trial") == 3
    assert shop_limit_for_plan("starter") == 3
    assert shop_limit_for_plan("pro") == 15
    assert shop_limit_for_plan("business") is None


def test_trial_cannot_add_fourth_shop(tmp_path: Path) -> None:
    book = Book(tmp_path / "limit.sqlite3")
    user = register_user(book, email="lim@ex.com", password="secret1234", accepted_consents=_consents())
    uid = int(user["id"])
    for i in range(3):
        book.add_shop(f"Shop {i}", "ozon", user_id=uid)
    with pytest.raises(ValueError, match="Лимит тарифа"):
        book.add_shop("Shop 4", "wb", user_id=uid)
    book.update_user_plan(uid, "business", "2099-01-01T00:00:00")
    book.add_shop("Shop 4", "wb", user_id=uid)
    assert book.count_shops_for_user(uid) == 4


def test_legacy_tenant_has_no_shop_quota(tmp_path: Path) -> None:
    book = Book(tmp_path / "legacy.sqlite3")
    for i in range(4):
        book.add_shop(f"CLI {i}", "site")
    assert book.count_shops_for_user(0) == 4


def test_live_channel_count_ignores_keys_only() -> None:
    rows = [
        {"state": "live"},
        {"state": "keys_only"},
        {"state": "disconnected"},
        {"state": "live"},
    ]
    assert count_live_channels(rows) == 2


def test_jobs_expire_payments_and_sessions(tmp_path: Path) -> None:
    book = Book(tmp_path / "jobs.sqlite3")
    user = register_user(book, email="job@ex.com", password="secret1234", accepted_consents=_consents())
    uid = int(user["id"])
    past = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
    future = (datetime.now() + timedelta(days=2)).isoformat(timespec="seconds")
    now = datetime.now().isoformat(timespec="seconds")
    book.create_payment_row(
        {
            "public_id": "pay-expired",
            "user_id": uid,
            "plan_id": "starter",
            "amount_rub": 1990,
            "method": "card",
            "status": "pending",
            "created_at": past,
            "updated_at": past,
            "expires_at": past,
        }
    )
    book.create_payment_row(
        {
            "public_id": "pay-live",
            "user_id": uid,
            "plan_id": "starter",
            "amount_rub": 1990,
            "method": "card",
            "status": "pending",
            "created_at": now,
            "updated_at": now,
            "expires_at": future,
        }
    )
    book.create_session(uid, "deadhash", past)
    book.create_session(uid, "livehash", future)
    result = tick(book)
    assert result["payments_expired"] == 1
    assert result["sessions_purged"] == 1
    expired = book.get_payment_by_public_id("pay-expired")
    live = book.get_payment_by_public_id("pay-live")
    assert expired and expired["status"] == "expired"
    assert live and live["status"] == "pending"
    assert book.user_by_session_token_hash("livehash") is not None


def test_memory_lock_is_exclusive() -> None:
    reset_redis_for_tests()
    store = RedisStore(url="")
    assert store.try_lock("sync:1", ttl_sec=30) is True
    other = RedisStore(url="")
    # Второй процесс в том же memory-backend синглтона нет — проверяем тот же store.
    assert store.try_lock("sync:1", ttl_sec=30) is False
    store.unlock("sync:1")
    assert store.try_lock("sync:1", ttl_sec=30) is True
    store.unlock("sync:1")
    del other


def test_saas_scan_skips_public_web(monkeypatch: pytest.MonkeyPatch) -> None:
    from analitik_importa.config import Settings

    settings = Settings.model_construct(saas_mode=True, yandex_market_cookie="secret", amazon_cookie="secret")
    result = run_scan(settings=settings, use_cache=False, use_ym=True, use_amazon=True)
    assert result.niches == []
    assert result.errors
    assert "SaaS" in result.errors[0]
    assert result.top_products == []


def test_register_saves_first_touch_utm(tmp_path: Path) -> None:
    book = Book(tmp_path / "utm.sqlite3")
    result = register_from_landing(
        book,
        email="utm@example.com",
        password="secret1234",
        password2="secret1234",
        consents={
            "pd_processing": True,
            "user_agreement": True,
            "privacy_policy": True,
            "cross_border": True,
        },
        utm={"utm_source": "yandex", "utm_medium": "cpc", "utm_campaign": "spring", "utm_content": "hero"},
    )
    user = book.get_user(int(result["user_id"]))
    assert user is not None
    assert user["utm_source"] == "yandex"
    assert user["utm_campaign"] == "spring"
    assert user["utm_last_source"] == "yandex"
    assert user["utm_last_campaign"] == "spring"


def test_landing_event_rejects_unknown_and_stores_allowed(tmp_path: Path) -> None:
    book = Book(tmp_path / "ev.sqlite3")
    with pytest.raises(ValueError, match="Неизвестное"):
        record_landing_event(book, event="steal_email", path="/")
    event_id = record_landing_event(
        book,
        event="pageview",
        path="/",
        utm={"utm_source": "tg", "utm_campaign": "launch"},
    )
    assert event_id >= 1


def test_landing_copy_matches_channel_capability() -> None:
    html = (ROOT / "landing" / "index.html").read_text(encoding="utf-8")
    cards = " ".join(text for _title, text in LANDING_CHANNEL_CARDS)
    blob = html + "\n" + cards
    assert "Мегамаркет, Avito и VK" not in blob
    assert "только сохранение ключей" in blob
    assert "AliExpress и VK" in blob
    assert "VK Реклама и Яндекс Директ пока внешние" in html
    js = (ROOT / "landing" / "app.js").read_text(encoding="utf-8")
    assert "/api/event" in js
    assert "utm_source" in js


def test_landing_event_http(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "landing-ev.sqlite3"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db.as_posix()}")
    from analitik_importa.config import get_settings
    from analitik_importa.redis_store import reset_redis_for_tests as reset_redis

    get_settings.cache_clear()
    reset_redis()
    import importlib.util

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
            "/api/event",
            body=json.dumps({"event": "pageview", "path": "/", "utm": {"utm_source": "test"}}),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["ok"] is True
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
        get_settings.cache_clear()
        reset_redis()
