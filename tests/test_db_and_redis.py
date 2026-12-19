"""DATABASE_URL (SQLite) + Redis store (memory fallback)."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.config import get_settings
from analitik_importa.db import parse_database_url, resolve_sqlite_path
from analitik_importa.redis_store import RedisStore, reset_redis_for_tests
from analitik_importa.storage import Book


@pytest.fixture(autouse=True)
def _reset(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    reset_redis_for_tests()
    yield
    get_settings.cache_clear()
    reset_redis_for_tests()


def test_database_url_defaults_to_sqlite(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("ANALITIK_DB", raising=False)
    get_settings.cache_clear()
    cfg = parse_database_url("")
    assert cfg.dialect == "sqlite"
    assert cfg.sqlite_path is not None
    assert cfg.sqlite_path.name == "analitik.db"


def test_database_url_sqlite_relative(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "custom.db"
    cfg = parse_database_url(f"sqlite:///{target.as_posix()}")
    assert cfg.dialect == "sqlite"
    path = resolve_sqlite_path(f"sqlite:///{target.as_posix()}")
    book = Book(path)
    assert book.path == path
    assert path.exists() or path.parent.exists()
    # create user table works
    uid = book.create_user_with_consents("sql_mem@test.local", "hash", name="t")
    assert book.get_user(uid)["email"] == "sql_mem@test.local"


def test_postgresql_url_parsed() -> None:
    cfg = parse_database_url("postgresql://user:pass@localhost:5432/analitik")
    assert cfg.dialect == "postgresql"
    assert cfg.sqlite_path is None
    assert cfg.url.startswith("postgresql://")


def test_redis_memory_sessions_and_rate() -> None:
    store = RedisStore(url="")
    assert store.backend == "memory"
    assert store.redis_available is False
    store.put_session("abc", 42, ttl_sec=60)
    assert store.get_session_user_id("abc") == 42
    store.delete_session("abc")
    assert store.get_session_user_id("abc") is None
    assert store.allow_rate("t:1", limit=2, window_sec=60) is True
    assert store.allow_rate("t:1", limit=2, window_sec=60) is True
    assert store.allow_rate("t:1", limit=2, window_sec=60) is False


def test_redis_autoscan_json_roundtrip() -> None:
    store = RedisStore(url="")
    key = store.autoscan_key("20990101")
    assert key == "ai:autoscan:0:20990101"
    payload = {"ym": {"q": [{"source": "yandex_market", "item_id": "1", "title": "t", "price": 10}]}}
    store.set_json(key, payload, ttl_sec=60)
    assert store.get_json(key)["ym"]["q"][0]["price"] == 10


def test_sql_entities_exist_in_book(tmp_path: Path) -> None:
    book = Book(tmp_path / "entities.db")
    with book._conn() as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for name in ("users", "sessions", "shops", "payments", "support_messages", "consent_records"):
        assert name in tables
