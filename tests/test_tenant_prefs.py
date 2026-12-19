"""Налоги и параметры кабинета арендатора не пишутся в общий .env."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.accounts import register_user
from analitik_importa.config import Settings
from analitik_importa.privacy import active_consents
from analitik_importa.shop_credentials import settings_for_cabinet
from analitik_importa.storage import Book
from analitik_importa.tenant_prefs import overlay_tenant_prefs, split_tenant_prefs


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def test_split_rejects_seller_and_platform_secrets() -> None:
    with pytest.raises(ValueError, match="OZON_API_KEY"):
        split_tenant_prefs({"TAX_MODE": "usn6", "OZON_API_KEY": "secret"})
    with pytest.raises(ValueError, match="USE_API_STUBS"):
        split_tenant_prefs({"USE_API_STUBS": True})
    with pytest.raises(ValueError, match="MPSTATS_TOKEN"):
        split_tenant_prefs({"MPSTATS_TOKEN": "tok"})


def test_overlay_coerces_types_and_ignores_unknown_stored_keys() -> None:
    base = Settings.model_construct(
        tax_mode="usn6",
        tax_rate_pct=6.0,
        shop_hide_zero_stock=False,
        lead_time_days=45,
        cny_rub_rate=12.5,
        shop_name="Operator",
    )
    overlaid = overlay_tenant_prefs(
        base,
        {
            "TAX_MODE": "usn15",
            "TAX_RATE_PCT": "15.0",
            "SHOP_HIDE_ZERO_STOCK": "true",
            "LEAD_TIME_DAYS": "30.0",
            "CNY_RUB_RATE": "11.2",
            "OZON_API_KEY": "must-not-apply",
        },
    )
    assert overlaid.tax_mode == "usn15"
    assert overlaid.tax_rate_pct == 15.0
    assert overlaid.shop_hide_zero_stock is True
    assert overlaid.lead_time_days == 30
    assert overlaid.cny_rub_rate == 11.2
    assert overlaid.shop_name == "Operator"


def test_tenant_prefs_are_isolated_and_deleted_with_account(tmp_path: Path) -> None:
    book = Book(tmp_path / "prefs.db")
    user_a = register_user(book, email="prefs-a@ex.com", password="secret1234", accepted_consents=_consents())
    user_b = register_user(book, email="prefs-b@ex.com", password="secret1234", accepted_consents=_consents())
    a = book.for_user(int(user_a["id"]))
    b = book.for_user(int(user_b["id"]))

    a.upsert_tenant_settings({"TAX_MODE": "npd", "TAX_RATE_PCT": 4, "SHOP_NAME": "Магазин A"})
    b.upsert_tenant_settings({"TAX_MODE": "osno", "SHOP_NAME": "Магазин B"})

    assert a.tenant_settings_map()["TAX_MODE"] == "npd"
    assert a.tenant_settings_map()["SHOP_NAME"] == "Магазин A"
    assert b.tenant_settings_map()["TAX_MODE"] == "osno"
    assert "TAX_RATE_PCT" not in b.tenant_settings_map()

    book.delete_user_and_data(int(user_a["id"]))
    assert a.tenant_settings_map() == {}
    assert b.tenant_settings_map()["SHOP_NAME"] == "Магазин B"


def test_registered_tenant_overlay_does_not_restore_env_seller_keys() -> None:
    base = Settings.model_construct(
        ozon_api_key="env-secret",
        tax_mode="usn6",
        saas_mode=False,
    )
    stripped = settings_for_cabinet(base, 9)
    overlaid = overlay_tenant_prefs(stripped, {"TAX_MODE": "usn15", "OZON_API_KEY": "injected"})
    assert overlaid.ozon_api_key == ""
    assert overlaid.tax_mode == "usn15"
