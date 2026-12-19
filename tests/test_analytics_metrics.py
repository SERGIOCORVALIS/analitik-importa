"""ABC/XYZ, deficit, summary and storage extensions."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from analitik_importa.analytics_metrics import (
    abc_label,
    build_deficit,
    build_product_analytics,
    demo_inventory_rows,
    demo_mp_finance,
    margin_rub_label,
    pnl_for_mode,
    previous_period,
    summary_from_pnl,
    turnover_buckets,
    xyz_label,
)
from analitik_importa.config import Settings
from analitik_importa.storage import Book


def test_abc_xyz_margin_labels() -> None:
    assert abc_label(0.5) == "A"
    assert abc_label(0.9) == "B"
    assert abc_label(0.99) == "C"
    assert xyz_label(0.2) == "X"
    assert xyz_label(0.7) == "Y"
    assert xyz_label(1.5) == "Z"
    assert margin_rub_label(100, [100, 50, 10]) in {"₽", "₽₽", "₽₽₽"}


def test_demo_product_analytics_and_deficit(tmp_path: Path) -> None:
    book = Book(tmp_path / "t.db")
    inv = demo_inventory_rows()
    fin = demo_mp_finance()
    rows = build_product_analytics(inv, fin, book)
    assert rows
    assert all(r.tags for r in rows)
    deficit = build_deficit(inv, horizon_days=30)
    assert isinstance(deficit, list)
    buckets = turnover_buckets(inv)
    assert "ending" in buckets and "all" in buckets


def test_summary_and_previous_period(tmp_path: Path) -> None:
    book = Book(tmp_path / "t2.db")
    s = Settings(tax_mode="usn6", tax_rate_pct=6)
    d1, d2 = date(2026, 11, 1), date(2026, 11, 30)
    pnl, fin = pnl_for_mode(book, s, d1, d2, {}, [], demo=True)
    assert fin
    k = summary_from_pnl(pnl)
    assert k.accruals > 0
    assert k.profit != 0 or k.bought_out > 0
    p1, p2 = previous_period(d1, d2)
    assert (p2 - p1).days == (d2 - d1).days


def test_tasks_and_site_orders(tmp_path: Path) -> None:
    book = Book(tmp_path / "t3.db")
    tid = book.add_task("Проверить отгрузку", due=date.today(), channel="Ozon")
    assert book.tasks("open")
    book.set_task_status(tid, "done")
    assert not book.tasks("open")
    oid = book.add_site_order("SKU-1", 2, 990, customer_name="Иван", phone="+7999")
    assert oid
    cust = book.customers_from_site_orders()
    assert cust and cust[0]["orders"] >= 1
    page = book.get_site_page("delivery")
    assert page and "Доставка" in page["title"]
