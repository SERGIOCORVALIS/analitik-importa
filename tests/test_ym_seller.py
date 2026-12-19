"""Yandex Market order flattening / finance helpers (no live API)."""

from __future__ import annotations

from datetime import date

from analitik_importa.clients.ym_seller import YmSellerClient


def test_flatten_order_dd_mm_yyyy_and_items() -> None:
    order = {
        "id": 42,
        "status": "PROCESSING",
        "creationDate": "10-12-2026 15:00:00",
        "items": [
            {"shopSku": "YM-1", "offerName": "Товар", "count": 3, "buyerPrice": 100},
        ],
    }
    rows = YmSellerClient.flatten_order(order)
    assert len(rows) == 1
    assert rows[0]["date"] == "2026-12-10"
    assert rows[0]["sku"] == "YM-1"
    assert rows[0]["qty"] == 3
    assert rows[0]["price"] == 300.0
    assert rows[0]["order_id"] == "42"


def test_flatten_cancelled_empty_items() -> None:
    order = {"id": 1, "status": "CANCELLED", "createdAt": "2026-12-01T10:00:00Z", "itemsTotal": 500}
    rows = YmSellerClient.flatten_order(order)
    assert rows[0]["cancelled"] is True
    assert rows[0]["price"] == 500.0


def test_inventory_includes_ym(tmp_path) -> None:
    from analitik_importa.config import Settings
    from analitik_importa.inventory import MpSnapshot, build_inventory
    from analitik_importa.storage import Book

    book = Book(tmp_path / "ym.db")
    s = Settings.model_construct(lead_time_days=40, safety_days=10, cover_days=60, sales_window_days=30)
    snap = MpSnapshot(window_days=30)
    snap.ym_stock = {"Z": {"qty": 12}}
    snap.ym_sales = {"Z": {"units": 30, "revenue": 3000}}
    snap.names = {"Z": "YM товар"}
    rows = {r["sku"]: r for r in build_inventory(book, snap, s)}
    assert rows["Z"]["ym"] == 12
    assert rows["Z"]["physical"] == 12
    assert rows["Z"]["sales_ym"] == 30
    assert rows["Z"]["per_day"] == 1.0
