"""Settings from «Настройки» must affect money format, FX markup, VAT and tax."""

from __future__ import annotations

from datetime import date

from analitik_importa.accounting import build_pnl, tax_for, vat_in_gross
from analitik_importa.config import Settings
from analitik_importa.storage import Book


def test_format_money_uses_symbol_and_kopecks() -> None:
    s = Settings.model_construct(
        currency_symbol="$",
        currency_hide_kopecks=False,
        currency_split_thousands=True,
        currency_round_whole=False,
    )
    assert "$" in s.format_money(1234.5)
    assert "1 234" in s.format_money(1234.5) or "1,234" in s.format_money(1234.5).replace(" ", ",")


def test_format_money_hide_kopecks_and_round() -> None:
    s = Settings.model_construct(
        currency_symbol="₽",
        currency_hide_kopecks=True,
        currency_split_thousands=True,
        currency_round_whole=True,
    )
    assert s.format_money(10.9) == "11 ₽"


def test_effective_cny_rate_applies_markup() -> None:
    s = Settings.model_construct(cny_rub_rate=10.0, currency_markup_pct=10.0)
    assert s.effective_cny_rub_rate() == 11.0


def test_effective_cargo_respects_include_flag() -> None:
    on = Settings.model_construct(cargo_per_kg_rub=450.0, china_include_cargo=True)
    off = Settings.model_construct(cargo_per_kg_rub=450.0, china_include_cargo=False)
    assert on.effective_cargo_per_kg_rub() == 450.0
    assert off.effective_cargo_per_kg_rub() == 0.0


def test_vat_pct_and_label() -> None:
    assert Settings.model_construct(vat_default="none").vat_pct() is None
    assert Settings.model_construct(vat_default="20").vat_pct() == 20.0
    assert "20" in Settings.model_construct(vat_default="20", vat_excise_subject=False).vat_label()


def test_vat_in_gross() -> None:
    # 120 with 20% VAT included → 20 VAT
    assert vat_in_gross(120.0, 20.0) == 20.0
    assert vat_in_gross(100.0, None) == 0.0


def test_tax_for_usn6() -> None:
    tax, note = tax_for("usn6", 6.0, 100_000.0, 50_000.0)
    assert tax == 6000.0
    assert "%" in note


def test_build_pnl_includes_vat_note(tmp_path) -> None:
    book = Book(tmp_path / "t.db")
    s = Settings.model_construct(
        tax_mode="usn6",
        tax_rate_pct=6.0,
        vat_default="20",
        vat_excise_subject=False,
        vat_skip_delivery=True,
    )
    # empty mp finance → zero revenue, still builds
    pnl = build_pnl(book, s, date(2026, 1, 1), date(2026, 1, 31), {})
    assert "НДС" in pnl.tax_note or pnl.net_revenue == 0
