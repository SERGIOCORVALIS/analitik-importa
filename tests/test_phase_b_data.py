"""Фаза B: индексы, журнал миграций, Redis fail-closed в prod."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.config import get_settings
from analitik_importa.redis_store import RedisStore, reset_redis_for_tests
from analitik_importa.runtime_guard import assert_runtime_ready
from analitik_importa.schema_migrate import MIGRATIONS, _postgres_statement
from analitik_importa.storage import Book


def test_postgres_migration_add_column_is_idempotent() -> None:
    rewritten = _postgres_statement("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
    assert "ADD COLUMN IF NOT EXISTS role" in rewritten
    again = _postgres_statement(rewritten)
    assert again.count("IF NOT EXISTS") == 1


def test_hot_path_indexes_and_migration_journal(tmp_path: Path) -> None:
    book = Book(tmp_path / "idx.sqlite3")
    with book._conn() as conn:
        indexes = {
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
        versions = [
            str(row[0]) for row in conn.execute("SELECT version FROM schema_migrations")
        ]
    for name in (
        "ix_stock_moves_user_dt",
        "ix_purchases_user_created",
        "ix_expenses_user_dt",
        "ix_site_orders_user_created",
        "ix_sync_runs_user_started",
        "ix_alerts_user_created",
        "ix_payments_user_created",
        "ix_sessions_user_expires",
        "ux_users_email",
    ):
        assert name in indexes
    assert MIGRATIONS[0][0] in versions
    Book(tmp_path / "idx.sqlite3")
    with book._conn() as conn:
        again = conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
    assert int(again) == len(MIGRATIONS)


def test_prod_requires_redis_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("REDIS_URL", "")
    get_settings.cache_clear()
    reset_redis_for_tests()
    with pytest.raises(RuntimeError, match="REDIS_URL"):
        RedisStore(url="")
    monkeypatch.setenv("DATABASE_URL", "postgresql://analitik:analitik@127.0.0.1:5432/analitik")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="REDIS_URL"):
        assert_runtime_ready()
    reset_redis_for_tests()


def test_dev_allows_memory_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "dev")
    store = RedisStore(url="")
    assert store.backend == "memory"
    assert_runtime_ready()
