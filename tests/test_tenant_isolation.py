"""Изоляция арендаторов: пользователь B не видит склад, заказы и магазины A."""

from __future__ import annotations

from pathlib import Path

from analitik_importa.accounts import register_user
from analitik_importa.privacy import active_consents
from analitik_importa.storage import Book
from analitik_importa.tenant import bind_tenant, reset_tenant


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def test_warehouse_and_orders_are_isolated(tmp_path: Path) -> None:
    book = Book(tmp_path / "tenant.db")
    user_a = register_user(book, email="a@ex.com", password="secret1234", accepted_consents=_consents())
    user_b = register_user(book, email="b@ex.com", password="secret1234", accepted_consents=_consents())
    a = book.for_user(int(user_a["id"]))
    b = book.for_user(int(user_b["id"]))

    a.upsert_product("SKU-A", "Товар A")
    a.add_move("SKU-A", 5, "receipt")
    a.add_site_order("SKU-A", 1, 1990, customer_name="Клиент A", phone="79001112233")
    a.add_shop("Ozon A", "ozon", credentials={"ozon_api_key": "secret-a"}, user_id=int(user_a["id"]))

    assert [p["sku"] for p in a.products()] == ["SKU-A"]
    assert b.products() == []
    assert a.own_stock() == {"SKU-A": 5}
    assert b.own_stock() == {}
    assert len(a.site_orders()) == 1
    assert b.site_orders() == []
    assert len(a.shops(active_only=True, user_id=int(user_a["id"]))) == 1
    assert b.shops(active_only=True, user_id=int(user_b["id"])) == []
    shop_a = a.shops(active_only=True, user_id=int(user_a["id"]))[0]
    assert b.get_shop(int(shop_a["id"]), user_id=int(user_b["id"])) is None


def test_same_sku_allowed_for_two_tenants(tmp_path: Path) -> None:
    book = Book(tmp_path / "sku.db")
    a = book.for_user(11)
    b = book.for_user(22)
    a.upsert_product("SHARED", "A")
    b.upsert_product("SHARED", "B")
    assert a.products()[0]["name"] == "A"
    assert b.products()[0]["name"] == "B"


def test_bind_tenant_scopes_default_book(tmp_path: Path) -> None:
    book = Book(tmp_path / "bind.db")
    token = bind_tenant(7)
    try:
        book.upsert_product("T7", "Seven")
        assert book.products()[0]["sku"] == "T7"
    finally:
        reset_tenant(token)
    reset_tenant()
    assert book.products() == []
    assert book.for_user(7).products()[0]["sku"] == "T7"


def test_legacy_sqlite_without_user_id_migrates(tmp_path: Path) -> None:
    import sqlite3

    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE products (
            sku TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            cost_rub REAL NOT NULL DEFAULT 0,
            lead_time_days INTEGER,
            safety_days INTEGER,
            cover_days INTEGER,
            supplier TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        INSERT INTO products (sku, name, created_at) VALUES ('OLD-1', 'Legacy', '2026-01-01T00:00:00');
        CREATE TABLE shops (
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
            note TEXT NOT NULL DEFAULT ''
        );
        """
    )
    conn.commit()
    conn.close()
    book = Book(path)
    rows = book.products()
    assert len(rows) == 1
    assert rows[0]["sku"] == "OLD-1"
    assert int(rows[0]["user_id"]) == 0


def test_delete_user_cascades_tenant_rows(tmp_path: Path) -> None:
    book = Book(tmp_path / "del-tenant.db")
    user = register_user(book, email="gone@ex.com", password="secret1234", accepted_consents=_consents())
    uid = int(user["id"])
    scoped = book.for_user(uid)
    scoped.upsert_product("DEL-1", "x")
    scoped.add_shop("WB", "wb", credentials={"wb_api_token": "tok"}, user_id=uid)
    book.delete_user_and_data(uid)
    assert scoped.products() == []
    assert scoped.shops(active_only=False, user_id=uid) == []
