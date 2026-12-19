"""Tenant isolation for the seller cabinet.

Каждый бизнес-ряд принадлежит ``user_id``. ``LEGACY_TENANT_ID = 0`` — локальный
однопользовательский режим (CLI, тесты, кабинет без аккаунта). Авторизованный
кабинет вызывает ``bind_tenant(user_id)`` на каждом прогоне Streamlit.
"""

from __future__ import annotations

import sqlite3
from contextvars import ContextVar, Token

LEGACY_TENANT_ID = 0

_tenant_id: ContextVar[int] = ContextVar("analitik_tenant_id", default=LEGACY_TENANT_ID)

# Таблицы склада / операционки / сайта — раньше были общей книгой без user_id.
TENANT_OWNED_TABLES: tuple[str, ...] = (
    "products",
    "stock_moves",
    "purchases",
    "expenses",
    "user_tasks",
    "site_orders",
    "reply_templates",
    "mp_messages",
    "mp_reviews",
    "site_pages",
    "sync_runs",
    "channel_status",
    "alerts_log",
    "niche_sku_links",
    "tenant_settings",
)


def current_tenant_id() -> int:
    return int(_tenant_id.get())


def bind_tenant(user_id: int | None) -> Token[int]:
    """Привязать текущий контекст к арендатору. ``None`` → legacy tenant 0."""
    tid = LEGACY_TENANT_ID if user_id is None else int(user_id)
    if tid < 0:
        raise ValueError("tenant user_id must be >= 0")
    return _tenant_id.set(tid)


def reset_tenant(token: Token[int] | None = None) -> None:
    if token is not None:
        _tenant_id.reset(token)
        return
    _tenant_id.set(LEGACY_TENANT_ID)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None


def _columns(conn: sqlite3.Connection, table: str) -> dict[str, sqlite3.Row]:
    return {str(r[1]): r for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _pk_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    ranked = sorted((r for r in cols if int(r[5]) > 0), key=lambda r: int(r[5]))
    return [str(r[1]) for r in ranked]


def _add_user_id_column(conn: sqlite3.Connection, table: str) -> None:
    cols = _columns(conn, table)
    if "user_id" in cols:
        conn.execute(f"UPDATE {table} SET user_id = ? WHERE user_id IS NULL", (LEGACY_TENANT_ID,))
        return
    conn.execute(
        f"ALTER TABLE {table} ADD COLUMN user_id INTEGER NOT NULL DEFAULT {LEGACY_TENANT_ID}"
    )


def _rebuild_products(conn: sqlite3.Connection) -> None:
    if not _table_exists(conn, "products"):
        return
    pk = _pk_columns(conn, "products")
    cols = _columns(conn, "products")
    if pk == ["user_id", "sku"] and "user_id" in cols:
        return
    conn.execute("ALTER TABLE products RENAME TO products_tenant_old")
    conn.execute(
        """
        CREATE TABLE products (
            user_id INTEGER NOT NULL DEFAULT 0,
            sku TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '',
            cost_rub REAL NOT NULL DEFAULT 0,
            lead_time_days INTEGER,
            safety_days INTEGER,
            cover_days INTEGER,
            supplier TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, sku)
        )
        """
    )
    old_cols = _columns(conn, "products_tenant_old")
    user_expr = "COALESCE(user_id, 0)" if "user_id" in old_cols else "0"
    conn.execute(
        f"""
        INSERT INTO products (
            user_id, sku, name, cost_rub, lead_time_days, safety_days, cover_days,
            supplier, notes, active, created_at
        )
        SELECT {user_expr}, sku, name, cost_rub, lead_time_days, safety_days, cover_days,
               supplier, notes, active, created_at
        FROM products_tenant_old
        """
    )
    conn.execute("DROP TABLE products_tenant_old")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_products_user ON products(user_id)")


def _rebuild_unique_channel_table(
    conn: sqlite3.Connection,
    *,
    table: str,
    create_sql: str,
    columns: tuple[str, ...],
) -> None:
    if not _table_exists(conn, table):
        return
    # Unique indexes: look at index list
    idx = conn.execute(f"PRAGMA index_list({table})").fetchall()
    has_tenant_unique = False
    for row in idx:
        if not int(row[2]):
            continue
        info = conn.execute(f"PRAGMA index_info({row[1]})").fetchall()
        names = [str(i[2]) for i in info]
        if names[:3] == ["user_id", "channel", "external_id"]:
            has_tenant_unique = True
            break
    cols = _columns(conn, table)
    if has_tenant_unique and "user_id" in cols:
        return
    old = f"{table}_tenant_old"
    conn.execute(f"ALTER TABLE {table} RENAME TO {old}")
    conn.execute(create_sql)
    old_cols = _columns(conn, old)
    user_expr = "COALESCE(user_id, 0)" if "user_id" in old_cols else "0"
    col_list = ", ".join(columns)
    select_list = ", ".join(user_expr if c == "user_id" else c for c in columns)
    conn.execute(f"INSERT INTO {table} ({col_list}) SELECT {select_list} FROM {old}")
    conn.execute(f"DROP TABLE {old}")


def _rebuild_site_pages(conn: sqlite3.Connection) -> None:
    if not _table_exists(conn, "site_pages"):
        return
    pk = _pk_columns(conn, "site_pages")
    if pk == ["user_id", "key"]:
        return
    conn.execute("ALTER TABLE site_pages RENAME TO site_pages_tenant_old")
    conn.execute(
        """
        CREATE TABLE site_pages (
            user_id INTEGER NOT NULL DEFAULT 0,
            key TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (user_id, key)
        )
        """
    )
    old_cols = _columns(conn, "site_pages_tenant_old")
    user_expr = "COALESCE(user_id, 0)" if "user_id" in old_cols else "0"
    conn.execute(
        f"""
        INSERT INTO site_pages (user_id, key, title, body)
        SELECT {user_expr}, key, title, body FROM site_pages_tenant_old
        """
    )
    conn.execute("DROP TABLE site_pages_tenant_old")


def _rebuild_channel_status(conn: sqlite3.Connection) -> None:
    if not _table_exists(conn, "channel_status"):
        return
    pk = _pk_columns(conn, "channel_status")
    if pk == ["user_id", "channel"]:
        return
    conn.execute("ALTER TABLE channel_status RENAME TO channel_status_tenant_old")
    conn.execute(
        """
        CREATE TABLE channel_status (
            user_id INTEGER NOT NULL DEFAULT 0,
            channel TEXT NOT NULL,
            updated TEXT NOT NULL,
            state TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            shop_names TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (user_id, channel)
        )
        """
    )
    old_cols = _columns(conn, "channel_status_tenant_old")
    user_expr = "COALESCE(user_id, 0)" if "user_id" in old_cols else "0"
    conn.execute(
        f"""
        INSERT INTO channel_status (user_id, channel, updated, state, detail, shop_names)
        SELECT {user_expr}, channel, updated, state, detail, shop_names
        FROM channel_status_tenant_old
        """
    )
    conn.execute("DROP TABLE channel_status_tenant_old")


def migrate_sqlite_tenant_schema(conn: sqlite3.Connection) -> None:
    """Идемпотентная миграция общей SQLite-книги к изоляции по user_id."""
    conn.execute("PRAGMA foreign_keys = OFF")
    _rebuild_products(conn)
    for table in TENANT_OWNED_TABLES:
        if table in {"products", "site_pages", "channel_status", "mp_messages", "mp_reviews"}:
            continue
        if _table_exists(conn, table):
            _add_user_id_column(conn, table)
            conn.execute(f"CREATE INDEX IF NOT EXISTS ix_{table}_user ON {table}(user_id)")

    _rebuild_unique_channel_table(
        conn,
        table="mp_messages",
        create_sql="""
        CREATE TABLE mp_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            channel TEXT NOT NULL,
            external_id TEXT NOT NULL,
            thread_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT '',
            synced_at TEXT NOT NULL,
            direction TEXT NOT NULL DEFAULT 'in',
            author TEXT NOT NULL DEFAULT '',
            text TEXT NOT NULL DEFAULT '',
            meta_json TEXT NOT NULL DEFAULT '{}',
            UNIQUE(user_id, channel, external_id)
        )
        """,
        columns=(
            "id",
            "user_id",
            "channel",
            "external_id",
            "thread_id",
            "created_at",
            "synced_at",
            "direction",
            "author",
            "text",
            "meta_json",
        ),
    )
    _rebuild_unique_channel_table(
        conn,
        table="mp_reviews",
        create_sql="""
        CREATE TABLE mp_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            channel TEXT NOT NULL,
            external_id TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT '',
            synced_at TEXT NOT NULL,
            sku TEXT NOT NULL DEFAULT '',
            rating REAL,
            text TEXT NOT NULL DEFAULT '',
            author TEXT NOT NULL DEFAULT '',
            answered INTEGER NOT NULL DEFAULT 0,
            meta_json TEXT NOT NULL DEFAULT '{}',
            UNIQUE(user_id, channel, external_id)
        )
        """,
        columns=(
            "id",
            "user_id",
            "channel",
            "external_id",
            "created_at",
            "synced_at",
            "sku",
            "rating",
            "text",
            "author",
            "answered",
            "meta_json",
        ),
    )
    _rebuild_site_pages(conn)
    _rebuild_channel_status(conn)

    if _table_exists(conn, "shops"):
        shop_cols = _columns(conn, "shops")
        if "user_id" not in shop_cols:
            conn.execute("ALTER TABLE shops ADD COLUMN user_id INTEGER")
        conn.execute(
            "UPDATE shops SET user_id = ? WHERE user_id IS NULL",
            (LEGACY_TENANT_ID,),
        )
        conn.execute("CREATE INDEX IF NOT EXISTS ix_shops_user_id ON shops(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_shops_user_channel ON shops(user_id, channel)")

    if _table_exists(conn, "stock_moves") and "user_id" in _columns(conn, "stock_moves"):
        conn.execute("CREATE INDEX IF NOT EXISTS ix_stock_moves_user_sku ON stock_moves(user_id, sku)")
    if _table_exists(conn, "purchases") and "user_id" in _columns(conn, "purchases"):
        conn.execute("CREATE INDEX IF NOT EXISTS ix_purchases_user_sku ON purchases(user_id, sku)")
    if _table_exists(conn, "site_orders") and "user_id" in _columns(conn, "site_orders"):
        conn.execute("CREATE INDEX IF NOT EXISTS ix_site_orders_user ON site_orders(user_id, id)")
    conn.execute("PRAGMA foreign_keys = ON")
