"""Avito flatten + alerts v2 + niche→SKU (no live API)."""

from __future__ import annotations

from pathlib import Path

from analitik_importa.alerts import evaluate_alerts, persist_alerts
from analitik_importa.clients.avito_seller import AvitoSellerClient
from analitik_importa.config import Settings
from analitik_importa.inventory import MpSnapshot, build_inventory
from analitik_importa.niche_to_sku import create_sku_from_niche
from analitik_importa.storage import Book


def test_avito_flatten_order() -> None:
    order = {
        "id": "ord-1",
        "status": "ready_to_ship",
        "createdAt": 1734307200,
        "items": [{"id": "111", "title": "Товар", "count": 2, "price": 500}],
    }
    rows = AvitoSellerClient.flatten_order(order)
    assert len(rows) == 1
    assert rows[0]["sku"] == "111"
    assert rows[0]["qty"] == 2
    assert rows[0]["price"] == 1000.0


def test_inventory_avito_qty(tmp_path: Path) -> None:
    b = Book(tmp_path / "av.db")
    s = Settings.model_construct(lead_time_days=40, safety_days=10, cover_days=60, sales_window_days=30)
    snap = MpSnapshot(window_days=30)
    snap.avito_stock = {"999": {"qty": 1}}
    snap.avito_item_status = {"999": "active"}
    snap.names = {"999": "Объявление"}
    rows = {r["sku"]: r for r in build_inventory(b, snap, s)}
    assert rows["999"]["avito"] == 1
    assert rows["999"]["physical"] == 1


def test_alerts_and_niche_sku(tmp_path: Path) -> None:
    b = Book(tmp_path / "al.db")
    s = Settings.model_construct(
        lead_time_days=40,
        safety_days=10,
        cover_days=60,
        sales_window_days=30,
        alert_stock_days=14,
        alert_margin_pct=15,
        alert_price_drop_pct=10,
        target_margin_pct=25,
        china_lead_remind=True,
    )
    snap = MpSnapshot(window_days=30)
    snap.ozon_stock = {"LOW": {"fbo": 2, "fbs": 0, "fbo_reserved": 0, "fbs_reserved": 0}}
    snap.ozon_sales = {"LOW": {"units": 60, "revenue": 60000}}
    events = evaluate_alerts(b, s, snap, margin_pct=5.0, revenue=10000)
    assert any(e.kind in {"stock_days", "reorder", "margin"} for e in events)
    n = persist_alerts(b, events)
    assert n >= 1
    assert b.recent_alerts(10)

    created = create_sku_from_niche(b, "Power Bank 20000", verdict="Брать", source="test")
    assert created["sku"].startswith("NICHE-")
    products = {p["sku"]: p for p in b.products()}
    assert created["sku"] in products
    assert b.niche_sku_links()
