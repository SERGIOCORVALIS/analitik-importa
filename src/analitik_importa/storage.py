"""SQL book: product catalog, warehouse, purchases, expenses. SQLite or PostgreSQL."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from analitik_importa.config import ROOT_DIR

def _default_db_path() -> Path:
    """Путь SQLite: DATABASE_URL / ANALITIK_DB / data/analitik.db."""
    try:
        from analitik_importa.db import resolve_sqlite_path

        return resolve_sqlite_path()
    except Exception:
        env = (os.environ.get("ANALITIK_DB") or "").strip()
        return Path(env) if env else ROOT_DIR / "data" / "analitik.db"


DB_PATH = _default_db_path()

MOVE_KINDS = {
    "receipt": "Приход (поставка из Китая)",
    "to_mp": "Отгрузка на склад маркетплейса",
    "return": "Возврат с маркетплейса",
    "writeoff": "Списание (брак, потеря)",
    "adjust": "Инвентаризация (корректировка)",
}
PURCHASE_STATUSES = {
    "ordered": "Заказано",
    "in_transit": "В пути",
    "received": "Получено",
    "cancelled": "Отменено",
}
EXPENSE_CATEGORIES = [
    "Реклама",
    "Упаковка и маркировка",
    "Фулфилмент",
    "Доставка до склада МП",
    "Сертификация",
    "Зарплата",
    "Аренда",
    "Сервисы и подписки",
    "Банк и эквайринг",
    "Прочее",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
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
);
CREATE TABLE IF NOT EXISTS stock_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    dt TEXT NOT NULL,
    sku TEXT NOT NULL,
    qty INTEGER NOT NULL,
    kind TEXT NOT NULL,
    mp TEXT,
    purchase_id INTEGER,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL,
    sku TEXT NOT NULL,
    qty INTEGER NOT NULL,
    unit_cny REAL NOT NULL,
    cny_rub_rate REAL NOT NULL,
    cargo_rub REAL NOT NULL DEFAULT 0,
    other_rub REAL NOT NULL DEFAULT 0,
    supplier TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ordered',
    eta TEXT,
    received_at TEXT,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    dt TEXT NOT NULL,
    category TEXT NOT NULL,
    amount REAL NOT NULL,
    mp TEXT,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS user_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL,
    title TEXT NOT NULL,
    due TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    channel TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS site_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL,
    customer_name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    sku TEXT NOT NULL,
    qty INTEGER NOT NULL DEFAULT 1,
    price_rub REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'new',
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS reply_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL DEFAULT 'review',
    title TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mp_messages (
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
);
CREATE TABLE IF NOT EXISTS mp_reviews (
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
);
CREATE TABLE IF NOT EXISTS site_pages (
    user_id INTEGER NOT NULL DEFAULT 0,
    key TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, key)
);
CREATE TABLE IF NOT EXISTS shops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    name TEXT NOT NULL,
    channel TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    credentials_json TEXT NOT NULL DEFAULT '{}',
    last_check TEXT,
    last_check_detail TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    note TEXT NOT NULL DEFAULT '',
    user_id INTEGER
);
CREATE INDEX IF NOT EXISTS ix_shops_user_id ON shops(user_id);
CREATE INDEX IF NOT EXISTS ix_shops_user_channel ON shops(user_id, channel);
CREATE TABLE IF NOT EXISTS support_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    direction TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    email_sent INTEGER NOT NULL DEFAULT 0,
    meta_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_support_user_created ON support_messages(user_id, created_at);
CREATE TABLE IF NOT EXISTS sync_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    started TEXT NOT NULL,
    finished TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    detail TEXT NOT NULL DEFAULT '',
    window_days INTEGER NOT NULL DEFAULT 30,
    channels_json TEXT NOT NULL DEFAULT '{}',
    errors_json TEXT NOT NULL DEFAULT '[]',
    stock_json TEXT NOT NULL DEFAULT '{}',
    orders_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS channel_status (
    user_id INTEGER NOT NULL DEFAULT 0,
    channel TEXT NOT NULL,
    updated TEXT NOT NULL,
    state TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    shop_names TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, channel)
);
CREATE TABLE IF NOT EXISTS alerts_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'mid',
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    sku TEXT NOT NULL DEFAULT '',
    meta_json TEXT NOT NULL DEFAULT '{}',
    acked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS niche_sku_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL,
    niche_name TEXT NOT NULL,
    sku TEXT NOT NULL,
    verdict TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'autoscan',
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL COLLATE NOCASE,
    password_hash TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    plan_id TEXT NOT NULL DEFAULT 'trial',
    plan_expires_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    role TEXT NOT NULL DEFAULT 'user',
    utm_source TEXT NOT NULL DEFAULT '',
    utm_medium TEXT NOT NULL DEFAULT '',
    utm_campaign TEXT NOT NULL DEFAULT '',
    utm_content TEXT NOT NULL DEFAULT '',
    utm_last_source TEXT NOT NULL DEFAULT '',
    utm_last_medium TEXT NOT NULL DEFAULT '',
    utm_last_campaign TEXT NOT NULL DEFAULT '',
    utm_last_content TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_email ON users(email);
CREATE INDEX IF NOT EXISTS ix_users_plan_expires ON users(plan_id, plan_expires_at);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_sessions_token_hash ON sessions(token_hash);
CREATE INDEX IF NOT EXISTS ix_sessions_user_expires ON sessions(user_id, expires_at);
CREATE TABLE IF NOT EXISTS consent_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    consent_type TEXT NOT NULL,
    document_version TEXT NOT NULL,
    accepted INTEGER NOT NULL DEFAULT 1,
    accepted_at TEXT NOT NULL,
    ip_address TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_consent_user_type ON consent_records(user_id, consent_type);
CREATE INDEX IF NOT EXISTS ix_consent_accepted_at ON consent_records(accepted_at);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT NOT NULL,
    user_id INTEGER,
    plan_id TEXT NOT NULL,
    amount_rub REAL NOT NULL,
    method TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    payload TEXT NOT NULL DEFAULT '',
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    paid_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_payments_public_id ON payments(public_id);
CREATE INDEX IF NOT EXISTS ix_payments_user_status ON payments(user_id, status);
CREATE INDEX IF NOT EXISTS ix_payments_status_expires ON payments(status, expires_at);
CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_password_resets_token ON password_resets(token_hash);
CREATE INDEX IF NOT EXISTS ix_password_resets_user ON password_resets(user_id, expires_at);
CREATE TABLE IF NOT EXISTS staff_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    user_id INTEGER,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_staff_audit_created ON staff_audit_log(created_at);
CREATE INDEX IF NOT EXISTS ix_stock_moves_user_dt ON stock_moves(user_id, dt);
CREATE INDEX IF NOT EXISTS ix_purchases_user_created ON purchases(user_id, created);
CREATE INDEX IF NOT EXISTS ix_expenses_user_dt ON expenses(user_id, dt);
CREATE INDEX IF NOT EXISTS ix_site_orders_user_created ON site_orders(user_id, created);
CREATE INDEX IF NOT EXISTS ix_sync_runs_user_started ON sync_runs(user_id, started);
CREATE INDEX IF NOT EXISTS ix_alerts_user_created ON alerts_log(user_id, created);
CREATE INDEX IF NOT EXISTS ix_payments_user_created ON payments(user_id, created_at);
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);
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
CREATE TABLE IF NOT EXISTS tenant_settings (
    user_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, key)
);
"""

TASK_STATUSES = {"open": "Открыта", "done": "Готово", "cancelled": "Отменена"}
SITE_ORDER_STATUSES = {
    "new": "Новый",
    "paid": "Оплачен",
    "shipped": "Отправлен",
    "cancelled": "Отменён",
}
SHOP_STATUSES = {
    "draft": "Черновик",
    "connected": "Подключён",
    "error": "Ошибка ключей",
    "disabled": "Отключён",
}
SHOP_CHANNELS = {
    "ozon": "Ozon",
    "wb": "Wildberries",
    "ym": "Яндекс.Маркет",
    "mega": "Мегамаркет",
    "avito": "Авито",
    "aliexpress": "AliExpress",
    "vk": "ВКонтакте",
    "ebay": "eBay",
    "amazon": "Amazon",
    "site": "Сайт",
}


class Book:
    def __init__(self, path: Path | None = None, *, user_id: int | None = None) -> None:
        from analitik_importa.db import parse_database_url

        self.dsn = ""
        if path is not None:
            self.dialect = "sqlite"
            self.path = Path(path)
        else:
            cfg = parse_database_url()
            self.dialect = cfg.dialect
            self.dsn = cfg.url
            self.path = cfg.sqlite_path if cfg.sqlite_path is not None else Path(".")
        if self.dialect == "sqlite":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._explicit_user_id = None if user_id is None else int(user_id)
        with self._conn() as c:
            from analitik_importa.schema_migrate import apply_migrations
            from analitik_importa.sql_compat import sqlite_schema_to_postgres
            from analitik_importa.tenant import migrate_sqlite_tenant_schema

            if self.dialect == "sqlite":
                migrate_sqlite_tenant_schema(c)
                c.executescript(SCHEMA)
                migrate_sqlite_tenant_schema(c)
            else:
                c.executescript(sqlite_schema_to_postgres(SCHEMA))
            apply_migrations(c)
            self._ensure_shop_user_id(c)
            self._ensure_user_role(c)
            self._ensure_user_utm(c)
            self._seed_site_pages(c)

    @property
    def tenant_id(self) -> int:
        if self._explicit_user_id is not None:
            return int(self._explicit_user_id)
        from analitik_importa.tenant import current_tenant_id

        return current_tenant_id()

    def for_user(self, user_id: int) -> Book:
        """Тот же файл БД, запросы только арендатора ``user_id``."""
        scoped = object.__new__(Book)
        scoped.path = self.path
        scoped.dialect = self.dialect
        scoped.dsn = self.dsn
        scoped._explicit_user_id = int(user_id)
        return scoped

    def _table_columns(self, c: Any, table: str) -> set[str]:
        if self.dialect == "sqlite":
            return {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
        rows = c.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = ?",
            (table,),
        ).fetchall()
        names: set[str] = set()
        for row in rows:
            names.add(str(row["column_name"] if "column_name" in row.keys() else row[0]))
        return names

    def _ensure_shop_user_id(self, c: Any) -> None:
        cols = self._table_columns(c, "shops")
        if "user_id" not in cols:
            c.execute("ALTER TABLE shops ADD COLUMN user_id INTEGER")
        c.execute("CREATE INDEX IF NOT EXISTS ix_shops_user_id ON shops(user_id)")
        c.execute("CREATE INDEX IF NOT EXISTS ix_shops_user_channel ON shops(user_id, channel)")
        # support_messages may be missing on older DBs
        c.execute(
            "CREATE TABLE IF NOT EXISTS support_messages ("
            + (
                "id BIGSERIAL PRIMARY KEY, "
                if self.dialect == "postgresql"
                else "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            )
            + "user_id INTEGER NOT NULL, "
            "direction TEXT NOT NULL, "
            "body TEXT NOT NULL, "
            "created_at TEXT NOT NULL, "
            "email_sent INTEGER NOT NULL DEFAULT 0, "
            "meta_json TEXT NOT NULL DEFAULT '{}')"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS ix_support_user_created ON support_messages(user_id, created_at)"
        )

    def _ensure_user_role(self, c: Any) -> None:
        cols = self._table_columns(c, "users")
        if "role" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")

    def _ensure_user_utm(self, c: Any) -> None:
        cols = self._table_columns(c, "users")
        for column in (
            "utm_source",
            "utm_medium",
            "utm_campaign",
            "utm_content",
            "utm_last_source",
            "utm_last_medium",
            "utm_last_campaign",
            "utm_last_content",
        ):
            if column not in cols:
                c.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

    def _seed_site_pages(self, c: Any) -> None:
        defaults = [
            ("payment", "Оплата", "Оплата картой, СБП или при получении. Реквизиты уточняйте у менеджера."),
            ("delivery", "Доставка", "Доставка по России: СДЭК, Boxberry, курьер. Срок 2–7 дней."),
            ("contacts", "Контакты", "Напишите на email support@example.com или в Telegram."),
            ("about", "О магазине", "Магазин на базе Analitik Importa — товары с проверкой юнит-экономики."),
            ("seo", "SEO", "title: Analitik Importa Shop\ndescription: Товары с маркетплейсов и импорта из Китая"),
            ("robots", "robots.txt", "User-agent: *\nAllow: /\nSitemap: /sitemap.xml"),
        ]
        from analitik_importa.tenant import LEGACY_TENANT_ID

        for key, title, body in defaults:
            c.execute(
                "INSERT OR IGNORE INTO site_pages (user_id, key, title, body) VALUES (?, ?, ?, ?)",
                (LEGACY_TENANT_ID, key, title, body),
            )

    @contextmanager
    def _conn(self) -> Iterator[Any]:
        if self.dialect == "postgresql":
            from analitik_importa.sql_compat import connect_postgres, release_postgres

            conn = connect_postgres(self.dsn)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn._raw.rollback()
                raise
            finally:
                release_postgres(conn)
            return
        conn = sqlite3.connect(self.path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _rows(self, sql: str, args: tuple = ()) -> list[dict[str, Any]]:
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    # -------------------------------------------------------------- products

    def products(self, active_only: bool = False) -> list[dict[str, Any]]:
        tid = self.tenant_id
        if active_only:
            return self._rows(
                "SELECT * FROM products WHERE user_id = ? AND active = 1 ORDER BY sku",
                (tid,),
            )
        return self._rows("SELECT * FROM products WHERE user_id = ? ORDER BY sku", (tid,))

    EDITABLE = ("name", "cost_rub", "lead_time_days", "safety_days", "cover_days", "supplier", "notes", "active")

    def upsert_product(self, sku: str, name: str = "") -> None:
        """Register a product; a marketplace name fills an empty name but never overwrites yours."""
        sku = sku.strip()
        if not sku:
            raise ValueError("Артикул не может быть пустым")
        tid = self.tenant_id
        with self._conn() as c:
            exists = c.execute(
                "SELECT name FROM products WHERE user_id = ? AND sku = ?",
                (tid, sku),
            ).fetchone()
            if exists is None:
                c.execute(
                    "INSERT INTO products (user_id, sku, name, created_at) VALUES (?, ?, ?, ?)",
                    (tid, sku, name, datetime.now().isoformat(timespec="seconds")),
                )
            elif name and not exists["name"]:
                c.execute(
                    "UPDATE products SET name = ? WHERE user_id = ? AND sku = ?",
                    (name, tid, sku),
                )

    def update_product(self, sku: str, **fields: Any) -> None:
        self.upsert_product(sku)
        with self._conn() as c:
            for key, value in fields.items():
                if key not in self.EDITABLE:
                    raise ValueError(f"Поле нельзя менять: {key}")
                c.execute(
                    f"UPDATE products SET {key} = ? WHERE user_id = ? AND sku = ?",
                    (value, self.tenant_id, sku),
                )

    def sync_names(self, items: dict[str, str]) -> int:
        """Register marketplace listings (sku -> name); returns how many were new."""
        known = {p["sku"] for p in self.products()}
        for sku, name in items.items():
            self.upsert_product(sku, name)
        return len(set(items) - known)

    # ------------------------------------------------------------ warehouse

    def add_move(self, sku: str, qty: int, kind: str, mp: str | None = None, note: str = "",
                 dt: date | None = None, purchase_id: int | None = None) -> None:
        if kind not in MOVE_KINDS:
            raise ValueError(f"Неизвестный тип движения: {kind}")
        if kind in ("to_mp", "writeoff") and qty > 0:
            qty = -qty
        if kind in ("receipt", "return") and qty < 0:
            qty = -qty
        self.upsert_product(sku)
        with self._conn() as c:
            c.execute(
                "INSERT INTO stock_moves (user_id, dt, sku, qty, kind, mp, purchase_id, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (self.tenant_id, (dt or date.today()).isoformat(), sku, int(qty), kind, mp, purchase_id, note),
            )

    def moves(self, limit: int = 500) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM stock_moves WHERE user_id = ? ORDER BY dt DESC, id DESC LIMIT ?",
            (self.tenant_id, limit),
        )

    def own_stock(self) -> dict[str, int]:
        rows = self._rows(
            "SELECT sku, SUM(qty) AS qty FROM stock_moves WHERE user_id = ? GROUP BY sku",
            (self.tenant_id,),
        )
        return {r["sku"]: int(r["qty"] or 0) for r in rows}

    def shipped_to_mp(self, d1: date, d2: date) -> dict[str, int]:
        rows = self._rows(
            "SELECT sku, -SUM(qty) AS qty FROM stock_moves "
            "WHERE user_id = ? AND kind = 'to_mp' AND dt BETWEEN ? AND ? GROUP BY sku",
            (self.tenant_id, d1.isoformat(), d2.isoformat()),
        )
        return {r["sku"]: int(r["qty"] or 0) for r in rows}

    # ------------------------------------------------------------ purchases

    @staticmethod
    def purchase_total(p: dict[str, Any]) -> float:
        return p["qty"] * p["unit_cny"] * p["cny_rub_rate"] + p["cargo_rub"] + p["other_rub"]

    def add_purchase(self, sku: str, qty: int, unit_cny: float, cny_rub_rate: float, cargo_rub: float = 0.0,
                     other_rub: float = 0.0, supplier: str = "", eta: date | None = None, note: str = "",
                     created: date | None = None) -> int:
        if qty <= 0:
            raise ValueError("Количество должно быть больше нуля")
        self.upsert_product(sku)
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO purchases (user_id, created, sku, qty, unit_cny, cny_rub_rate, cargo_rub, other_rub, supplier, eta, note)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (self.tenant_id, (created or date.today()).isoformat(), sku, int(qty), unit_cny, cny_rub_rate, cargo_rub, other_rub,
                 supplier, eta.isoformat() if eta else None, note),
            )
            return int(cur.lastrowid)

    def purchases(self) -> list[dict[str, Any]]:
        rows = self._rows(
            "SELECT * FROM purchases WHERE user_id = ? ORDER BY created DESC, id DESC",
            (self.tenant_id,),
        )
        for r in rows:
            r["total_rub"] = round(self.purchase_total(r), 2)
            r["unit_rub"] = round(r["total_rub"] / r["qty"], 2) if r["qty"] else 0.0
        return rows

    def set_purchase_status(self, purchase_id: int, status: str) -> None:
        if status not in PURCHASE_STATUSES:
            raise ValueError(f"Неизвестный статус: {status}")
        if status == "received":
            self.receive_purchase(purchase_id)
            return
        with self._conn() as c:
            c.execute(
                "UPDATE purchases SET status = ? WHERE id = ? AND user_id = ? AND status != 'received'",
                (status, purchase_id, self.tenant_id),
            )

    def receive_purchase(self, purchase_id: int, stock_elsewhere: int = 0, dt: date | None = None) -> None:
        """Put goods on the own warehouse and update moving-average unit cost.

        stock_elsewhere: units of this SKU already on marketplace warehouses (they carry the old cost).
        All writes run in one SQLite transaction so a crash cannot duplicate stock or skip cost.
        """
        when = (dt or date.today()).isoformat()
        with self._conn() as c:
            tid = self.tenant_id
            row = c.execute(
                "SELECT * FROM purchases WHERE id = ? AND user_id = ?",
                (purchase_id, tid),
            ).fetchone()
            if row is None:
                raise ValueError(f"Закупка #{purchase_id} не найдена")
            p = dict(row)
            if p["status"] == "received":
                return
            sku = p["sku"]
            qty = int(p["qty"])
            unit = self.purchase_total(p) / qty
            own = c.execute(
                "SELECT COALESCE(SUM(qty), 0) AS qty FROM stock_moves WHERE user_id = ? AND sku = ?",
                (tid, sku),
            ).fetchone()
            old_qty = max(0, int(own["qty"]) + stock_elsewhere)
            product = c.execute(
                "SELECT cost_rub, name FROM products WHERE user_id = ? AND sku = ?",
                (tid, sku),
            ).fetchone()
            old_cost = float(product["cost_rub"]) if product else 0.0
            new_cost = unit if old_qty == 0 or old_cost == 0 else (old_qty * old_cost + qty * unit) / (old_qty + qty)
            claimed = c.execute(
                "UPDATE purchases SET status = 'received', received_at = ? "
                "WHERE id = ? AND user_id = ? AND status != 'received'",
                (when, purchase_id, tid),
            ).rowcount
            if not claimed:
                return
            if product is None:
                c.execute(
                    "INSERT INTO products (user_id, sku, name, cost_rub, created_at) VALUES (?, ?, '', ?, ?)",
                    (tid, sku, round(new_cost, 2), datetime.now().isoformat(timespec="seconds")),
                )
            else:
                c.execute(
                    "UPDATE products SET cost_rub = ? WHERE user_id = ? AND sku = ?",
                    (round(new_cost, 2), tid, sku),
                )
            c.execute(
                "INSERT INTO stock_moves (user_id, dt, sku, qty, kind, mp, purchase_id, note) "
                "VALUES (?, ?, ?, ?, 'receipt', NULL, ?, ?)",
                (tid, when, sku, qty, purchase_id, f"Закупка #{purchase_id}"),
            )

    def in_transit(self) -> dict[str, int]:
        rows = self._rows(
            "SELECT sku, SUM(qty) AS qty FROM purchases "
            "WHERE user_id = ? AND status IN ('ordered', 'in_transit') GROUP BY sku",
            (self.tenant_id,),
        )
        return {r["sku"]: int(r["qty"] or 0) for r in rows}

    def purchases_paid(self, d1: date, d2: date) -> float:
        rows = self._rows(
            "SELECT * FROM purchases WHERE user_id = ? AND status != 'cancelled' AND created BETWEEN ? AND ?",
            (self.tenant_id, d1.isoformat(), d2.isoformat()),
        )
        return round(sum(self.purchase_total(r) for r in rows), 2)

    # ------------------------------------------------------------- expenses

    def add_expense(self, amount: float, category: str, dt: date | None = None, mp: str | None = None, note: str = "") -> None:
        if amount <= 0:
            raise ValueError("Сумма должна быть больше нуля")
        with self._conn() as c:
            c.execute(
                "INSERT INTO expenses (user_id, dt, category, amount, mp, note) VALUES (?, ?, ?, ?, ?, ?)",
                (self.tenant_id, (dt or date.today()).isoformat(), category, amount, mp, note),
            )

    def expenses(self, d1: date | None = None, d2: date | None = None) -> list[dict[str, Any]]:
        if d1 and d2:
            return self._rows(
                "SELECT * FROM expenses WHERE user_id = ? AND dt BETWEEN ? AND ? ORDER BY dt DESC, id DESC",
                (self.tenant_id, d1.isoformat(), d2.isoformat()),
            )
        return self._rows(
            "SELECT * FROM expenses WHERE user_id = ? ORDER BY dt DESC, id DESC",
            (self.tenant_id,),
        )

    def delete_expense(self, expense_id: int) -> None:
        with self._conn() as c:
            c.execute(
                "DELETE FROM expenses WHERE id = ? AND user_id = ?",
                (expense_id, self.tenant_id),
            )

    # --------------------------------------------------------------- tasks

    def add_task(self, title: str, due: date | None = None, channel: str = "", note: str = "") -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO user_tasks (user_id, created, title, due, channel, note) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    self.tenant_id,
                    datetime.now().isoformat(timespec="seconds"),
                    title.strip(),
                    due.isoformat() if due else None,
                    channel,
                    note,
                ),
            )
            return int(cur.lastrowid)

    def tasks(self, status: str | None = "open") -> list[dict[str, Any]]:
        if status:
            return self._rows(
                "SELECT * FROM user_tasks WHERE user_id = ? AND status = ? ORDER BY due IS NULL, due, id DESC",
                (self.tenant_id, status),
            )
        return self._rows(
            "SELECT * FROM user_tasks WHERE user_id = ? ORDER BY id DESC",
            (self.tenant_id,),
        )

    def set_task_status(self, task_id: int, status: str) -> None:
        if status not in TASK_STATUSES:
            raise ValueError(f"Неизвестный статус задачи: {status}")
        with self._conn() as c:
            c.execute(
                "UPDATE user_tasks SET status = ? WHERE id = ? AND user_id = ?",
                (status, task_id, self.tenant_id),
            )

    # ---------------------------------------------------------- site orders

    def add_site_order(
        self,
        sku: str,
        qty: int,
        price_rub: float,
        customer_name: str = "",
        phone: str = "",
        email: str = "",
        note: str = "",
    ) -> int:
        self.upsert_product(sku)
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO site_orders (user_id, created, customer_name, phone, email, sku, qty, price_rub, note)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    self.tenant_id,
                    datetime.now().isoformat(timespec="seconds"),
                    customer_name,
                    phone,
                    email,
                    sku,
                    int(qty),
                    float(price_rub),
                    note,
                ),
            )
            return int(cur.lastrowid)

    def site_orders(self) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM site_orders WHERE user_id = ? ORDER BY id DESC",
            (self.tenant_id,),
        )

    def set_site_order_status(self, order_id: int, status: str) -> None:
        if status not in SITE_ORDER_STATUSES:
            raise ValueError(f"Неизвестный статус заказа: {status}")
        with self._conn() as c:
            c.execute(
                "UPDATE site_orders SET status = ? WHERE id = ? AND user_id = ?",
                (status, order_id, self.tenant_id),
            )

    # -------------------------------------------------------------- dialogs

    def reply_templates(self, kind: str | None = None) -> list[dict[str, Any]]:
        if kind:
            return self._rows(
                "SELECT * FROM reply_templates WHERE user_id = ? AND kind = ? ORDER BY id",
                (self.tenant_id, kind),
            )
        return self._rows(
            "SELECT * FROM reply_templates WHERE user_id = ? ORDER BY kind, id",
            (self.tenant_id,),
        )

    def add_reply_template(self, title: str, body: str, kind: str = "review") -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO reply_templates (user_id, kind, title, body) VALUES (?, ?, ?, ?)",
                (self.tenant_id, kind, title.strip(), body.strip()),
            )
            return int(cur.lastrowid)

    def delete_reply_template(self, template_id: int) -> None:
        with self._conn() as c:
            c.execute(
                "DELETE FROM reply_templates WHERE id = ? AND user_id = ?",
                (template_id, self.tenant_id),
            )

    def upsert_mp_message(
        self,
        channel: str,
        external_id: str,
        *,
        thread_id: str = "",
        created_at: str = "",
        direction: str = "in",
        author: str = "",
        text: str = "",
        meta: dict[str, Any] | None = None,
    ) -> None:
        import json

        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "INSERT INTO mp_messages (user_id, channel, external_id, thread_id, created_at, synced_at, "
                "direction, author, text, meta_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(user_id, channel, external_id) DO UPDATE SET "
                "thread_id = excluded.thread_id, created_at = excluded.created_at, "
                "synced_at = excluded.synced_at, direction = excluded.direction, "
                "author = excluded.author, text = excluded.text, meta_json = excluded.meta_json",
                (
                    self.tenant_id,
                    channel,
                    str(external_id),
                    thread_id,
                    created_at,
                    now,
                    direction,
                    author,
                    text,
                    json.dumps(meta or {}, ensure_ascii=False),
                ),
            )

    def upsert_mp_review(
        self,
        channel: str,
        external_id: str,
        *,
        created_at: str = "",
        sku: str = "",
        rating: float | None = None,
        text: str = "",
        author: str = "",
        answered: bool = False,
        meta: dict[str, Any] | None = None,
    ) -> None:
        import json

        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "INSERT INTO mp_reviews (user_id, channel, external_id, created_at, synced_at, sku, rating, "
                "text, author, answered, meta_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(user_id, channel, external_id) DO UPDATE SET "
                "created_at = excluded.created_at, synced_at = excluded.synced_at, "
                "sku = excluded.sku, rating = excluded.rating, text = excluded.text, "
                "author = excluded.author, answered = excluded.answered, meta_json = excluded.meta_json",
                (
                    self.tenant_id,
                    channel,
                    str(external_id),
                    created_at,
                    now,
                    sku,
                    rating,
                    text,
                    author,
                    1 if answered else 0,
                    json.dumps(meta or {}, ensure_ascii=False),
                ),
            )

    def mp_messages(self, channel: str | None = None, *, limit: int = 100) -> list[dict[str, Any]]:
        import json

        if channel:
            rows = self._rows(
                "SELECT * FROM mp_messages WHERE user_id = ? AND channel = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (self.tenant_id, channel, int(limit)),
            )
        else:
            rows = self._rows(
                "SELECT * FROM mp_messages WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (self.tenant_id, int(limit)),
            )
        for r in rows:
            try:
                r["meta"] = json.loads(r.get("meta_json") or "{}")
            except Exception:
                r["meta"] = {}
        return rows

    def mp_reviews(self, channel: str | None = None, *, limit: int = 100) -> list[dict[str, Any]]:
        import json

        if channel:
            rows = self._rows(
                "SELECT * FROM mp_reviews WHERE user_id = ? AND channel = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (self.tenant_id, channel, int(limit)),
            )
        else:
            rows = self._rows(
                "SELECT * FROM mp_reviews WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (self.tenant_id, int(limit)),
            )
        for r in rows:
            try:
                r["meta"] = json.loads(r.get("meta_json") or "{}")
            except Exception:
                r["meta"] = {}
            r["answered"] = bool(r.get("answered"))
        return rows

    def mp_comm_counts(self) -> dict[str, dict[str, int]]:
        msg = self._rows(
            "SELECT channel, COUNT(*) AS n FROM mp_messages WHERE user_id = ? GROUP BY channel",
            (self.tenant_id,),
        )
        rev = self._rows(
            "SELECT channel, COUNT(*) AS n FROM mp_reviews WHERE user_id = ? GROUP BY channel",
            (self.tenant_id,),
        )
        out: dict[str, dict[str, int]] = {}
        for r in msg:
            out.setdefault(str(r["channel"]), {})["messages"] = int(r["n"])
        for r in rev:
            out.setdefault(str(r["channel"]), {})["reviews"] = int(r["n"])
        return out

    # ------------------------------------------------------------ site pages

    def _ensure_tenant_site_pages(self) -> None:
        if self.tenant_id == 0:
            return
        existing = self._rows(
            "SELECT key FROM site_pages WHERE user_id = ? LIMIT 1",
            (self.tenant_id,),
        )
        if existing:
            return
        with self._conn() as c:
            defaults = c.execute(
                "SELECT key, title, body FROM site_pages WHERE user_id = 0"
            ).fetchall()
            for row in defaults:
                c.execute(
                    "INSERT OR IGNORE INTO site_pages (user_id, key, title, body) VALUES (?, ?, ?, ?)",
                    (self.tenant_id, row["key"], row["title"], row["body"]),
                )

    def site_pages(self) -> list[dict[str, Any]]:
        self._ensure_tenant_site_pages()
        return self._rows(
            "SELECT * FROM site_pages WHERE user_id = ? ORDER BY key",
            (self.tenant_id,),
        )

    def get_site_page(self, key: str) -> dict[str, Any] | None:
        self._ensure_tenant_site_pages()
        rows = self._rows(
            "SELECT * FROM site_pages WHERE user_id = ? AND key = ?",
            (self.tenant_id, key),
        )
        return rows[0] if rows else None

    def set_site_page(self, key: str, title: str, body: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO site_pages (user_id, key, title, body) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(user_id, key) DO UPDATE SET title = excluded.title, body = excluded.body",
                (self.tenant_id, key, title, body),
            )

    def customers_from_site_orders(self) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT customer_name AS name, phone, email, COUNT(*) AS orders, SUM(price_rub * qty) AS revenue "
            "FROM site_orders WHERE user_id = ? AND (customer_name != '' OR phone != '' OR email != '') "
            "GROUP BY customer_name, phone, email ORDER BY revenue DESC",
            (self.tenant_id,),
        )

    # ----------------------------------------------------------------- shops

    def add_shop(
        self,
        name: str,
        channel: str,
        credentials: dict[str, Any] | None = None,
        note: str = "",
        status: str = "draft",
        *,
        user_id: int | None = None,
    ) -> int:
        """Создать кабинет МП (дочерняя сущность аккаунта пользователя).

        Один ``users.id`` → много строк ``shops`` (Ozon/WB/…). Отдельный login на магазин не создаём.
        """
        from analitik_importa.crypto_credentials import encrypt_credentials, require_encryption_for_write

        if channel not in SHOP_CHANNELS:
            raise ValueError(f"Неизвестный канал: {channel}")
        if status not in SHOP_STATUSES:
            raise ValueError(f"Неизвестный статус магазина: {status}")
        owner = int(user_id) if user_id is not None else self.tenant_id
        self._assert_shop_quota(owner)
        payload = credentials or {}
        if payload:
            require_encryption_for_write()
            stored = encrypt_credentials(payload)
        else:
            stored = "{}"
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO shops (created, updated, name, channel, status, credentials_json, note, user_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    now,
                    now,
                    name.strip(),
                    channel,
                    status,
                    stored,
                    note,
                    owner,
                ),
            )
            return int(cur.lastrowid)

    def _decode_shop_row(self, row: dict[str, Any]) -> dict[str, Any]:
        from analitik_importa.crypto_credentials import decrypt_credentials

        row["credentials"] = decrypt_credentials(row.get("credentials_json") or "{}")
        return row

    def tenant_ids_with_active_shops(self, *, after_id: int = -1, limit: int = 20) -> list[int]:
        """Пачка арендаторов с активными магазинами и живым тарифом.

        ``user_id = 0`` — legacy CLI-контур без проверки подписки.
        """
        from analitik_importa.accounts import _iso, _now

        cap = max(1, int(limit))
        now_iso = _iso(_now())
        rows = self._rows(
            "SELECT DISTINCT s.user_id AS user_id FROM shops s "
            "WHERE s.is_active = 1 AND s.user_id > ? AND ("
            "s.user_id = 0 OR EXISTS ("
            "SELECT 1 FROM users u WHERE u.id = s.user_id AND u.is_active = 1 "
            "AND u.plan_expires_at <> '' AND u.plan_expires_at >= ?"
            ")) ORDER BY s.user_id LIMIT ?",
            (int(after_id), now_iso, cap),
        )
        return [int(row["user_id"]) for row in rows]

    def shops(
        self,
        channel: str | None = None,
        active_only: bool = True,
        *,
        user_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Список кабинетов МП текущего арендатора. ``user_id`` сужает выборку явно."""
        owner = int(user_id) if user_id is not None else self.tenant_id
        clauses: list[str] = ["user_id = ?"]
        args: list[Any] = [owner]
        if channel:
            clauses.append("channel = ?")
            args.append(channel)
        if active_only:
            clauses.append("is_active = 1")
        where = " WHERE " + " AND ".join(clauses)
        rows = self._rows(f"SELECT * FROM shops{where} ORDER BY id DESC", tuple(args))
        return [self._decode_shop_row(r) for r in rows]

    def get_shop(self, shop_id: int, *, user_id: int | None = None) -> dict[str, Any] | None:
        owner = int(user_id) if user_id is not None else self.tenant_id
        rows = self._rows(
            "SELECT * FROM shops WHERE id = ? AND user_id = ? LIMIT 1",
            (int(shop_id), owner),
        )
        if not rows:
            return None
        return self._decode_shop_row(rows[0])

    def _assert_shop_quota(self, owner: int) -> None:
        from analitik_importa.accounts import shop_limit_for_plan
        from analitik_importa.tenant import LEGACY_TENANT_ID

        if int(owner) == LEGACY_TENANT_ID:
            return
        user = self.get_user(int(owner))
        if not user:
            return
        from analitik_importa.accounts import subscription_active

        if not subscription_active(user):
            raise ValueError("Подписка истекла — добавление магазина доступно после оплаты тарифа.")
        limit = shop_limit_for_plan(str(user.get("plan_id") or "trial"))
        if limit is None:
            return
        used = self.count_shops_for_user(int(owner), active_only=True)
        if used >= int(limit):
            raise ValueError(
                f"Лимит тарифа: не больше {limit} магазинов. "
                "Смените тариф в разделе «Оплата» или отключите неиспользуемый кабинет."
            )

    def count_shops_for_user(self, user_id: int, *, active_only: bool = True) -> int:
        if active_only:
            rows = self._rows(
                "SELECT COUNT(*) AS n FROM shops WHERE user_id = ? AND is_active = 1",
                (int(user_id),),
            )
        else:
            rows = self._rows("SELECT COUNT(*) AS n FROM shops WHERE user_id = ?", (int(user_id),))
        return int(rows[0]["n"]) if rows else 0

    def update_shop(
        self,
        shop_id: int,
        *,
        name: str | None = None,
        credentials: dict[str, Any] | None = None,
        status: str | None = None,
        note: str | None = None,
        last_check_detail: str | None = None,
        is_active: int | None = None,
    ) -> None:
        from analitik_importa.crypto_credentials import encrypt_credentials, require_encryption_for_write

        fields: list[str] = ["updated = ?"]
        args: list[Any] = [datetime.now().isoformat(timespec="seconds")]
        if name is not None:
            fields.append("name = ?")
            args.append(name.strip())
        if credentials is not None:
            if credentials:
                require_encryption_for_write()
                stored = encrypt_credentials(credentials)
            else:
                stored = "{}"
            fields.append("credentials_json = ?")
            args.append(stored)
        if status is not None:
            if status not in SHOP_STATUSES:
                raise ValueError(f"Неизвестный статус магазина: {status}")
            fields.append("status = ?")
            args.append(status)
        if note is not None:
            fields.append("note = ?")
            args.append(note)
        if last_check_detail is not None:
            fields.append("last_check = ?")
            fields.append("last_check_detail = ?")
            args.append(datetime.now().isoformat(timespec="seconds"))
            args.append(last_check_detail)
        if is_active is not None:
            fields.append("is_active = ?")
            args.append(int(is_active))
        args.extend([shop_id, self.tenant_id])
        with self._conn() as c:
            c.execute(
                f"UPDATE shops SET {', '.join(fields)} WHERE id = ? AND user_id = ?",
                tuple(args),
            )

    def delete_shop(self, shop_id: int) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE shops SET is_active = 0, status = 'disabled', updated = ? WHERE id = ? AND user_id = ?",
                (datetime.now().isoformat(timespec="seconds"), shop_id, self.tenant_id),
            )

    # ----------------------------------------------------------------- sync

    def start_sync_run(self, window_days: int = 30) -> int:
        import json

        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO sync_runs (user_id, started, status, window_days, channels_json, errors_json, stock_json) "
                "VALUES (?, ?, 'running', ?, '{}', '[]', '{}')",
                (self.tenant_id, now, int(window_days)),
            )
            return int(cur.lastrowid)

    def finish_sync_run(
        self,
        run_id: int,
        *,
        status: str,
        detail: str = "",
        channels: dict[str, Any] | None = None,
        errors: list[str] | None = None,
        stock: dict[str, Any] | None = None,
        orders_count: int = 0,
    ) -> None:
        import json

        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "UPDATE sync_runs SET finished = ?, status = ?, detail = ?, channels_json = ?, "
                "errors_json = ?, stock_json = ?, orders_count = ? WHERE id = ? AND user_id = ?",
                (
                    now,
                    status,
                    detail,
                    json.dumps(channels or {}, ensure_ascii=False),
                    json.dumps(errors or [], ensure_ascii=False),
                    json.dumps(stock or {}, ensure_ascii=False),
                    int(orders_count),
                    run_id,
                    self.tenant_id,
                ),
            )

    def latest_sync_run(self) -> dict[str, Any] | None:
        import json

        rows = self._rows(
            "SELECT * FROM sync_runs WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (self.tenant_id,),
        )
        if not rows:
            return None
        r = rows[0]
        for key in ("channels_json", "errors_json", "stock_json"):
            try:
                r[key.replace("_json", "")] = json.loads(r.get(key) or ("{}" if "errors" not in key else "[]"))
            except Exception:
                r[key.replace("_json", "")] = {} if "errors" not in key else []
        return r

    def upsert_channel_status(self, channel: str, state: str, detail: str = "", shop_names: str = "") -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "INSERT INTO channel_status (user_id, channel, updated, state, detail, shop_names) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(user_id, channel) DO UPDATE SET updated = excluded.updated, state = excluded.state, "
                "detail = excluded.detail, shop_names = excluded.shop_names",
                (self.tenant_id, channel, now, state, detail, shop_names),
            )

    def channel_statuses(self) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM channel_status WHERE user_id = ? ORDER BY channel",
            (self.tenant_id,),
        )

    def tenant_settings_map(self) -> dict[str, str]:
        rows = self._rows(
            "SELECT key, value FROM tenant_settings WHERE user_id = ? ORDER BY key",
            (self.tenant_id,),
        )
        return {str(row["key"]): str(row["value"]) for row in rows}

    def upsert_tenant_settings(self, values: dict[str, object]) -> None:
        from analitik_importa.tenant_prefs import split_tenant_prefs

        cleaned = split_tenant_prefs(values)
        if not cleaned:
            return
        with self._conn() as c:
            for key, value in cleaned.items():
                c.execute(
                    "INSERT INTO tenant_settings (user_id, key, value) VALUES (?, ?, ?) "
                    "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
                    (self.tenant_id, key, value),
                )

    def add_alert(
        self,
        kind: str,
        message: str,
        *,
        level: str = "mid",
        sku: str = "",
        meta: dict[str, Any] | None = None,
    ) -> int:
        import json

        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO alerts_log (user_id, created, level, kind, message, sku, meta_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.tenant_id, now, level, kind, message, sku, json.dumps(meta or {}, ensure_ascii=False)),
            )
            return int(cur.lastrowid)

    def recent_alerts(self, limit: int = 50, *, unacked_only: bool = False) -> list[dict[str, Any]]:
        import json

        sql = "SELECT * FROM alerts_log WHERE user_id = ?"
        args: list[Any] = [self.tenant_id]
        if unacked_only:
            sql += " AND acked = 0"
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(int(limit))
        rows = self._rows(sql, tuple(args))
        for r in rows:
            try:
                r["meta"] = json.loads(r.get("meta_json") or "{}")
            except Exception:
                r["meta"] = {}
        return rows

    def ack_alert(self, alert_id: int) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE alerts_log SET acked = 1 WHERE id = ? AND user_id = ?",
                (alert_id, self.tenant_id),
            )

    def link_niche_sku(
        self,
        niche_name: str,
        sku: str,
        *,
        verdict: str = "",
        source: str = "autoscan",
        note: str = "",
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO niche_sku_links (user_id, created, niche_name, sku, verdict, source, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.tenant_id, now, niche_name.strip(), sku.strip(), verdict, source, note),
            )
            return int(cur.lastrowid)

    def niche_sku_links(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM niche_sku_links WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (self.tenant_id, int(limit)),
        )

    # --------------------------------------------------------------- accounts

    def create_user(
        self,
        email: str,
        password_hash: str,
        *,
        name: str = "",
        plan_id: str = "trial",
        plan_expires_at: str | None = None,
    ) -> int:
        email_n = email.strip().lower()
        if not email_n or "@" not in email_n:
            raise ValueError("Некорректный email")
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO users (email, password_hash, name, plan_id, plan_expires_at, is_active, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                (email_n, password_hash, name.strip(), plan_id, plan_expires_at, now, now),
            )
            return int(cur.lastrowid)

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        rows = self._rows("SELECT * FROM users WHERE email = ? LIMIT 1", (email.strip().lower(),))
        return rows[0] if rows else None

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        rows = self._rows("SELECT * FROM users WHERE id = ? LIMIT 1", (int(user_id),))
        return rows[0] if rows else None

    def set_user_role(self, user_id: int, role: str) -> None:
        role_n = (role or "").strip().lower()
        if role_n not in {"user", "staff"}:
            raise ValueError("Роль должна быть user или staff.")
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "UPDATE users SET role = ?, updated_at = ? WHERE id = ?",
                (role_n, now, int(user_id)),
            )

    def set_user_attribution(
        self,
        user_id: int,
        *,
        utm_source: str = "",
        utm_medium: str = "",
        utm_campaign: str = "",
        utm_content: str = "",
    ) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE users SET utm_source = ?, utm_medium = ?, utm_campaign = ?, utm_content = ? "
                "WHERE id = ? AND utm_source = '' AND utm_campaign = ''",
                (
                    (utm_source or "")[:120],
                    (utm_medium or "")[:120],
                    (utm_campaign or "")[:120],
                    (utm_content or "")[:120],
                    int(user_id),
                ),
            )

    def set_user_last_attribution(
        self,
        user_id: int,
        *,
        utm_source: str = "",
        utm_medium: str = "",
        utm_campaign: str = "",
        utm_content: str = "",
    ) -> None:
        """Last-touch: пустой визит не затирает предыдущую кампанию."""
        source = (utm_source or "")[:120]
        medium = (utm_medium or "")[:120]
        campaign = (utm_campaign or "")[:120]
        content = (utm_content or "")[:120]
        if not (source or medium or campaign or content):
            return
        with self._conn() as c:
            c.execute(
                "UPDATE users SET utm_last_source = ?, utm_last_medium = ?, "
                "utm_last_campaign = ?, utm_last_content = ? WHERE id = ?",
                (source, medium, campaign, content, int(user_id)),
            )

    def add_landing_event(
        self,
        *,
        event: str,
        path: str = "",
        utm_source: str = "",
        utm_medium: str = "",
        utm_campaign: str = "",
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO landing_events (created_at, event, path, utm_source, utm_medium, utm_campaign) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    now,
                    (event or "")[:64],
                    (path or "")[:200],
                    (utm_source or "")[:120],
                    (utm_medium or "")[:120],
                    (utm_campaign or "")[:120],
                ),
            )
            return int(cur.lastrowid)

    def expire_pending_payments(self, *, now: str | None = None) -> int:
        stamp = now or datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "UPDATE payments SET status = 'expired', updated_at = ? "
                "WHERE status = 'pending' AND expires_at < ?",
                (stamp, stamp),
            )
            return int(cur.rowcount or 0)

    def purge_expired_sessions(self, *, now: str | None = None) -> int:
        stamp = now or datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute("DELETE FROM sessions WHERE expires_at < ?", (stamp,))
            return int(cur.rowcount or 0)

    def list_support_inbox(self, *, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT user_id, MAX(created_at) AS last_at, COUNT(*) AS n "
            "FROM support_messages GROUP BY user_id ORDER BY last_at DESC LIMIT ?",
            (int(limit),),
        )

    def update_user_plan(self, user_id: int, plan_id: str, plan_expires_at: str, *, is_active: int = 1) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "UPDATE users SET plan_id = ?, plan_expires_at = ?, is_active = ?, updated_at = ? WHERE id = ?",
                (plan_id, plan_expires_at, int(is_active), now, int(user_id)),
            )

    def delete_user_and_data(self, user_id: int) -> None:
        """Право на удаление аккаунта и связанных ПДн (точечные DELETE по user_id)."""
        uid = int(user_id)
        with self._conn() as c:
            c.execute("DELETE FROM consent_records WHERE user_id = ?", (uid,))
            c.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
            c.execute("DELETE FROM payments WHERE user_id = ?", (uid,))
            c.execute("DELETE FROM support_messages WHERE user_id = ?", (uid,))
            c.execute("DELETE FROM shops WHERE user_id = ?", (uid,))
            for table in (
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
            ):
                c.execute(f"DELETE FROM {table} WHERE user_id = ?", (uid,))
            c.execute("DELETE FROM password_resets WHERE user_id = ?", (uid,))
            c.execute("DELETE FROM users WHERE id = ?", (uid,))

    def add_consent_records(self, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        with self._conn() as c:
            c.executemany(
                "INSERT INTO consent_records (user_id, consent_type, document_version, accepted, accepted_at, ip_address, user_agent) "
                "VALUES (:user_id, :consent_type, :document_version, :accepted, :accepted_at, :ip_address, :user_agent)",
                rows,
            )
            return len(rows)

    def create_user_with_consents(
        self,
        email: str,
        password_hash: str,
        *,
        name: str = "",
        plan_id: str = "trial",
        plan_expires_at: str | None = None,
        consent_rows: list[dict[str, Any]] | None = None,
    ) -> int:
        """Атомарно: пользователь + согласия в одной транзакции (без лишних шагов UI)."""
        email_n = email.strip().lower()
        if not email_n or "@" not in email_n:
            raise ValueError("Некорректный email")
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO users (email, password_hash, name, plan_id, plan_expires_at, is_active, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                (email_n, password_hash, name.strip(), plan_id, plan_expires_at, now, now),
            )
            uid = int(cur.lastrowid)
            rows = list(consent_rows or [])
            for r in rows:
                r = dict(r)
                r["user_id"] = uid
                c.execute(
                    "INSERT INTO consent_records (user_id, consent_type, document_version, accepted, accepted_at, ip_address, user_agent) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        uid,
                        r["consent_type"],
                        r["document_version"],
                        int(r.get("accepted") or 1),
                        r["accepted_at"],
                        r.get("ip_address") or "",
                        r.get("user_agent") or "",
                    ),
                )
            return uid


    def consents_for_user(self, user_id: int) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM consent_records WHERE user_id = ? ORDER BY accepted_at DESC, id DESC",
            (int(user_id),),
        )

    def create_session(self, user_id: int, token_hash: str, expires_at: str) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO sessions (user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (int(user_id), token_hash, expires_at, now),
            )
            return int(cur.lastrowid)

    def user_by_session_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        rows = self._rows(
            "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ? AND s.expires_at >= ? LIMIT 1",
            (token_hash, datetime.now().isoformat(timespec="seconds")),
        )
        return rows[0] if rows else None

    def delete_session_by_hash(self, token_hash: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_sessions_for_user(self, user_id: int) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM sessions WHERE user_id = ?", (int(user_id),))

    def update_user_password(self, user_id: int, password_hash: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (password_hash, now, int(user_id)),
            )

    def create_password_reset(self, user_id: int, token_hash: str, expires_at: str) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "UPDATE password_resets SET used = 1 WHERE user_id = ? AND used = 0",
                (int(user_id),),
            )
            cur = c.execute(
                "INSERT INTO password_resets (user_id, token_hash, expires_at, used, created_at) "
                "VALUES (?, ?, ?, 0, ?)",
                (int(user_id), token_hash, expires_at, now),
            )
            return int(cur.lastrowid)

    def consume_password_reset(self, token_hash: str) -> dict[str, Any] | None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            row = c.execute(
                "SELECT * FROM password_resets WHERE token_hash = ? AND used = 0 AND expires_at >= ? LIMIT 1",
                (token_hash, now),
            ).fetchone()
            if row is None:
                return None
            claimed = c.execute(
                "UPDATE password_resets SET used = 1 WHERE id = ? AND used = 0",
                (int(row["id"]),),
            ).rowcount
            if not claimed:
                return None
            return dict(row)

    def add_staff_audit(
        self,
        *,
        actor: str,
        action: str,
        user_id: int | None = None,
        detail: str = "",
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO staff_audit_log (created_at, actor, action, user_id, detail) "
                "VALUES (?, ?, ?, ?, ?)",
                (now, actor, action, None if user_id is None else int(user_id), detail[:500]),
            )
            return int(cur.lastrowid)

    def create_payment_row(self, row: dict[str, Any]) -> int:
        import json

        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO payments (public_id, user_id, plan_id, amount_rub, method, status, payload, meta_json, "
                "created_at, updated_at, expires_at, paid_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["public_id"],
                    row.get("user_id"),
                    row["plan_id"],
                    float(row["amount_rub"]),
                    row["method"],
                    row.get("status") or "pending",
                    row.get("payload") or "",
                    json.dumps(row.get("meta") or {}, ensure_ascii=False),
                    row["created_at"],
                    row["updated_at"],
                    row["expires_at"],
                    row.get("paid_at"),
                ),
            )
            return int(cur.lastrowid)

    def get_payment_by_public_id(self, public_id: str) -> dict[str, Any] | None:
        import json

        rows = self._rows("SELECT * FROM payments WHERE public_id = ? LIMIT 1", (public_id,))
        if not rows:
            return None
        r = rows[0]
        try:
            r["meta"] = json.loads(r.get("meta_json") or "{}")
        except json.JSONDecodeError:
            r["meta"] = {}
        return r

    def list_payments_for_user(self, user_id: int, *, limit: int = 50) -> list[dict[str, Any]]:
        import json

        rows = self._rows(
            "SELECT * FROM payments WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (int(user_id), int(limit)),
        )
        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                r["meta"] = json.loads(r.get("meta_json") or "{}")
            except json.JSONDecodeError:
                r["meta"] = {}
            out.append(r)
        return out

    def list_sessions_for_user(self, user_id: int, *, limit: int = 20) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT id, user_id, expires_at, created_at FROM sessions "
            "WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (int(user_id), int(limit)),
        )

    def list_session_token_hashes(self, user_id: int) -> list[str]:
        rows = self._rows(
            "SELECT token_hash FROM sessions WHERE user_id = ?",
            (int(user_id),),
        )
        return [str(row["token_hash"]) for row in rows]

    def update_payment_row(self, public_id: str, **fields: Any) -> None:
        import json

        allowed = {"status", "payload", "meta", "updated_at", "paid_at", "expires_at"}
        sets: list[str] = []
        args: list[Any] = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k == "meta":
                sets.append("meta_json = ?")
                args.append(json.dumps(v or {}, ensure_ascii=False))
            else:
                sets.append(f"{k} = ?")
                args.append(v)
        if not sets:
            return
        args.append(public_id)
        with self._conn() as c:
            c.execute(f"UPDATE payments SET {', '.join(sets)} WHERE public_id = ?", tuple(args))

    # ---------------------------------------------------------- support chat

    def add_support_message(
        self,
        user_id: int,
        *,
        direction: str,
        body: str,
        email_sent: bool = False,
        meta: dict[str, Any] | None = None,
    ) -> int:
        import json

        direction = (direction or "").strip().lower()
        if direction not in ("user", "staff"):
            raise ValueError("direction must be user|staff")
        text = (body or "").strip()
        if not text:
            raise ValueError("Пустое сообщение")
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO support_messages (user_id, direction, body, created_at, email_sent, meta_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    int(user_id),
                    direction,
                    text,
                    now,
                    1 if email_sent else 0,
                    json.dumps(meta or {}, ensure_ascii=False),
                ),
            )
            return int(cur.lastrowid)

    def list_support_messages(self, user_id: int, *, limit: int = 100) -> list[dict[str, Any]]:
        import json

        rows = self._rows(
            "SELECT * FROM support_messages WHERE user_id = ? ORDER BY created_at ASC, id ASC LIMIT ?",
            (int(user_id), int(limit)),
        )
        for r in rows:
            try:
                r["meta"] = json.loads(r.get("meta_json") or "{}")
            except json.JSONDecodeError:
                r["meta"] = {}
        return rows
