"""Честный health/ready, Redis live path, сброс пароля без ложного SMTP."""

from __future__ import annotations

import importlib.util
import json
import os
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from analitik_importa.config import get_settings
from analitik_importa.redis_store import RedisStore, reset_redis_for_tests
from analitik_importa.runtime_guard import health_ready_payload
from analitik_importa.storage import Book

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _reset_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("ANALITIK_DB", str(tmp_path / "health.sqlite3"))
    monkeypatch.setenv("REDIS_URL", "")
    get_settings.cache_clear()
    reset_redis_for_tests()
    Book(tmp_path / "health.sqlite3")
    yield
    get_settings.cache_clear()
    reset_redis_for_tests()


def test_health_ready_dev_memory_is_not_live_redis() -> None:
    status, payload = health_ready_payload()
    assert status == 200
    assert payload["ok"] is True
    assert payload["db"] is True
    assert payload["redis"] is False
    assert payload["redis_backend"] == "memory"


def test_health_ready_prod_without_live_redis_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("REDIS_URL", "")
    get_settings.cache_clear()
    reset_redis_for_tests()
    status, payload = health_ready_payload()
    assert status == 503
    assert payload["ok"] is False
    assert payload["redis"] is False
    assert payload["redis_backend"] in {"memory", "unavailable"}


def test_landing_health_ready_payload() -> None:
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
        conn.request("GET", "/health/ready")
        response = conn.getresponse()
        body = json.loads(response.read().decode("utf-8"))
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert response.status == 200
    assert body["ok"] is True
    assert body["redis"] is False
    assert body["redis_backend"] == "memory"


@pytest.mark.integration
def test_live_redis_store_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    url = (os.environ.get("TEST_REDIS_URL") or "").strip()
    if not url:
        pytest.skip("TEST_REDIS_URL не задан")
    monkeypatch.setenv("REDIS_URL", url)
    get_settings.cache_clear()
    reset_redis_for_tests()
    store = RedisStore(url=url)
    assert store.backend == "redis"
    assert store.redis_available is True
    key = "ai:test:live-redis"
    store.set_json(key, {"ok": True}, ttl_sec=30)
    assert store.get_json(key) == {"ok": True}
    store.put_session("livehash", 7, ttl_sec=30)
    assert store.get_session_user_id("livehash") == 7
    store.delete_session("livehash")
    assert store.get_session_user_id("livehash") is None
