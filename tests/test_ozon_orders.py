"""Ozon posting → order line flattening (no live API)."""

from __future__ import annotations

from analitik_importa.clients.ozon_seller import OzonSellerClient


def test_flatten_fbs_posting_products() -> None:
    posting = {
        "posting_number": "12345-0001",
        "order_id": 999,
        "status": "awaiting_packaging",
        "created_at": "2026-12-10T12:00:00Z",
        "products": [
            {"offer_id": "SKU-A", "name": "Товар A", "quantity": 2, "price": "1500"},
            {"offer_id": "SKU-B", "name": "Товар B", "quantity": 1, "price": "500.5"},
        ],
    }
    rows = OzonSellerClient._flatten_posting(posting, scheme="FBS")
    assert len(rows) == 2
    assert rows[0]["sku"] == "SKU-A"
    assert rows[0]["qty"] == 2
    assert rows[0]["price"] == 3000.0
    assert rows[0]["scheme"] == "FBS"
    assert rows[0]["status"] == "awaiting_packaging"
    assert rows[0]["posting_number"] == "12345-0001"
    assert rows[1]["price"] == 500.5


def test_flatten_cancelled_and_empty_products() -> None:
    posting = {
        "posting_number": "X-1",
        "status": "cancelled",
        "created_at": "2026-12-01T00:00:00Z",
        "products": [],
    }
    rows = OzonSellerClient._flatten_posting(posting, scheme="FBO")
    assert len(rows) == 1
    assert rows[0]["cancelled"] is True
    assert rows[0]["scheme"] == "FBO"


def test_ozon_status_label_ru() -> None:
    from analitik_importa.orders_feed import ozon_status_label

    assert ozon_status_label("delivered") == "Доставлен"
    assert ozon_status_label("cancelled") == "Отменён"
    assert ozon_status_label("weird_status") == "weird_status"
