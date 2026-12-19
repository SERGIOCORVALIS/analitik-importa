"""Версионированные миграции. Журнал schema_migrations общий для SQLite и PostgreSQL."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from analitik_importa.sql_compat import split_script

MIGRATIONS: tuple[tuple[str, str], ...] = (
    (
        "20261218_hot_path_indexes",
        """
        CREATE INDEX IF NOT EXISTS ix_stock_moves_user_dt ON stock_moves(user_id, dt);
        CREATE INDEX IF NOT EXISTS ix_purchases_user_created ON purchases(user_id, created);
        CREATE INDEX IF NOT EXISTS ix_expenses_user_dt ON expenses(user_id, dt);
        CREATE INDEX IF NOT EXISTS ix_site_orders_user_created ON site_orders(user_id, created);
        CREATE INDEX IF NOT EXISTS ix_sync_runs_user_started ON sync_runs(user_id, started);
        CREATE INDEX IF NOT EXISTS ix_alerts_user_created ON alerts_log(user_id, created);
        CREATE INDEX IF NOT EXISTS ix_payments_user_created ON payments(user_id, created_at);
        """,
    ),
    (
        "20261218_user_role",
        "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user';",
    ),
    (
        "20261218_user_utm",
        """
        ALTER TABLE users ADD COLUMN utm_source TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN utm_medium TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN utm_campaign TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN utm_content TEXT NOT NULL DEFAULT '';
        """,
    ),
    (
        "20261218_user_utm_last",
        """
        ALTER TABLE users ADD COLUMN utm_last_source TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN utm_last_medium TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN utm_last_campaign TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN utm_last_content TEXT NOT NULL DEFAULT '';
        """,
    ),
    (
        "20261218_landing_events",
        """
        CREATE TABLE IF NOT EXISTS landing_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            event TEXT NOT NULL,
            path TEXT NOT NULL DEFAULT '',
            utm_source TEXT NOT NULL DEFAULT '',
            utm_medium TEXT NOT NULL DEFAULT '',
            utm_campaign TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS ix_landing_events_created ON landing_events(created_at, event);
        """,
    ),
    (
        "20261218_tenant_settings",
        """
        CREATE TABLE IF NOT EXISTS tenant_settings (
            user_id INTEGER NOT NULL,
            key TEXT NOT NULL,
            value TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (user_id, key)
        );
        """,
    ),
)


def apply_sqlite_migrations(conn: Any) -> list[str]:
    return apply_migrations(conn)


def _postgres_statement(stmt: str) -> str:
    """SQLite-текст миграции → PostgreSQL: serial и безопасный ADD COLUMN."""
    out = stmt.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
    upper = out.upper()
    if "ADD COLUMN IF NOT EXISTS" not in upper and "ADD COLUMN" in upper:
        out = out.replace("ADD COLUMN", "ADD COLUMN IF NOT EXISTS")
        out = out.replace("ADD COLUMN IF NOT EXISTS IF NOT EXISTS", "ADD COLUMN IF NOT EXISTS")
    return out


def _already_applied_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return "duplicate column" in message or "already exists" in message


def _execute_migration_statement(conn: Any, stmt: str, *, dialect: str) -> None:
    """Выполнить один statement. На Postgres ошибка не должна рвать всю транзакцию."""
    if dialect != "postgresql":
        try:
            conn.execute(stmt)
        except Exception as exc:
            if _already_applied_error(exc):
                return
            raise
        return
    conn.execute("SAVEPOINT analitik_migration_stmt")
    try:
        conn.execute(stmt)
    except Exception as exc:
        conn.execute("ROLLBACK TO SAVEPOINT analitik_migration_stmt")
        if _already_applied_error(exc):
            return
        raise
    conn.execute("RELEASE SAVEPOINT analitik_migration_stmt")


def apply_migrations(conn: Any) -> list[str]:
    """Применить недостающие версии. Возвращает список только что применённых version id."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {str(row[0]) for row in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    just_applied: list[str] = []
    now = datetime.now().isoformat(timespec="seconds")
    dialect = getattr(conn, "dialect", "sqlite")
    for version, sql in MIGRATIONS:
        if version in applied:
            continue
        statements = split_script(sql if ";" in sql else sql.rstrip() + ";")
        if dialect == "postgresql":
            statements = [_postgres_statement(stmt) for stmt in statements]
        for stmt in statements:
            _execute_migration_statement(conn, stmt, dialect=dialect)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, now),
        )
        just_applied.append(version)
    return just_applied
