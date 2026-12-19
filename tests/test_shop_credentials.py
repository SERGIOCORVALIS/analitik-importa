"""Multi-shop credentials: overlays, dedupe, merge — no live API."""

from __future__ import annotations

from pathlib import Path

from analitik_importa.config import Settings
from analitik_importa.shop_credentials import (
    env_payload_from_credentials,
    fingerprint_credentials,
    fingerprint_settings,
    iter_channel_cabinets,
    merge_sum_maps,
    patch_from_credentials,
    settings_for_cabinet,
    settings_for_shop,
    shops_fingerprint,
)
from analitik_importa.inventory import MpSnapshot
from analitik_importa.sync_service import build_channel_status_map
from analitik_importa.tenant import bind_tenant, reset_tenant
from analitik_importa.trend_scan import scans_dir
from analitik_importa.storage import Book


def test_patch_and_settings_for_shop() -> None:
    base = Settings.model_construct(ozon_client_id="env-id", ozon_api_key="env-key", wb_api_token="env-wb")
    shop = {"credentials": {"ozon_client_id": "shop-id", "ozon_api_key": "shop-key"}}
    s = settings_for_shop(base, shop)
    assert s.ozon_client_id == "shop-id"
    assert s.ozon_api_key == "shop-key"
    assert s.wb_api_token == "env-wb"  # untouched


def test_env_payload_only_known_keys() -> None:
    payload = env_payload_from_credentials({"ozon_api_key": "x", "unknown": "y", "wb_api_token": "t"})
    assert payload == {"OZON_API_KEY": "x", "WB_API_TOKEN": "t"}
    assert patch_from_credentials({"ozon_client_id": "1"}) == {"ozon_client_id": "1"}


def test_iter_cabinets_dedupes_shop_matching_env(tmp_path: Path) -> None:
    b = Book(tmp_path / "s.db")
    base = Settings.model_construct(ozon_client_id="same", ozon_api_key="key", wb_api_token="")
    b.add_shop(
        "Ozon A",
        "ozon",
        credentials={"ozon_client_id": "same", "ozon_api_key": "key"},
        status="connected",
    )
    # Same credentials as .env → one cabinet
    cabs = iter_channel_cabinets(base, "ozon", b)
    assert len(cabs) == 1
    assert cabs[0][0] is not None
    assert cabs[0][0]["name"] == "Ozon A"

    # Second shop with different keys → two cabinets; .env still deduped against first
    b.add_shop(
        "Ozon B",
        "ozon",
        credentials={"ozon_client_id": "other", "ozon_api_key": "key2"},
        status="connected",
    )
    cabs2 = iter_channel_cabinets(base, "ozon", b)
    assert len(cabs2) == 2
    names = { (shop or {}).get("name") for shop, _ in cabs2 }
    assert names == {"Ozon A", "Ozon B"}


def test_iter_cabinets_falls_back_to_env(tmp_path: Path) -> None:
    b = Book(tmp_path / "s2.db")
    base = Settings.model_construct(wb_api_token="tok", ozon_client_id="", ozon_api_key="")
    cabs = iter_channel_cabinets(base, "wb", b)
    assert len(cabs) == 1
    assert cabs[0][0] is None
    assert cabs[0][1].wb_api_token == "tok"


def test_fingerprints_stable() -> None:
    a = fingerprint_credentials("ozon", {"ozon_client_id": "1", "ozon_api_key": "2"})
    b = fingerprint_credentials("ozon", {"ozon_client_id": "1", "ozon_api_key": "2"})
    c = fingerprint_credentials("ozon", {"ozon_client_id": "1", "ozon_api_key": "3"})
    assert a == b and a != c
    s = Settings.model_construct(ozon_client_id="1", ozon_api_key="2")
    assert fingerprint_settings(s, "ozon") == a


def test_merge_sum_maps() -> None:
    dst: dict = {}
    merge_sum_maps(dst, {"A": {"fbo": 1, "fbs": 2}}, ("fbo", "fbs"))
    merge_sum_maps(dst, {"A": {"fbo": 3, "fbs": 0}, "B": {"fbo": 5, "fbs": 1}}, ("fbo", "fbs"))
    assert dst["A"]["fbo"] == 4 and dst["A"]["fbs"] == 2
    assert dst["B"]["fbo"] == 5


def test_shops_fingerprint_changes(tmp_path: Path) -> None:
    b = Book(tmp_path / "fp.db")
    f0 = shops_fingerprint(b)
    b.add_shop("X", "wb", credentials={"wb_api_token": "t1"}, status="connected")
    f1 = shops_fingerprint(b)
    assert f0 != f1


def test_registered_tenant_does_not_inherit_env_seller_keys(tmp_path: Path) -> None:
    book = Book(tmp_path / "tenant-env.db")
    tenant = book.for_user(9)
    base = Settings.model_construct(
        ozon_client_id="env-id",
        ozon_api_key="env-key",
        wb_api_token="env-wb",
        saas_mode=False,
    )
    stripped = settings_for_cabinet(base, 9)
    assert stripped.ozon_api_key == ""
    assert stripped.wb_api_token == ""
    assert settings_for_cabinet(base, 0).ozon_api_key == "env-key"
    assert iter_channel_cabinets(base, "ozon", tenant) == []
    snap = MpSnapshot(window_days=30)
    status = build_channel_status_map(base, tenant, snap)
    assert status["ozon"]["state"] == "disconnected"
    assert status["site"]["state"] == "disconnected"
    tenant.add_shop("Витрина", "site", user_id=9, status="connected")
    status_site = build_channel_status_map(base, tenant, snap)
    assert status_site["site"]["state"] == "live"


def test_scans_are_tenant_scoped(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("analitik_importa.trend_scan.reports_dir", lambda: tmp_path)
    token = bind_tenant(4)
    try:
        scoped = scans_dir()
        assert scoped == tmp_path / "scans" / "4"
    finally:
        reset_tenant(token)
    reset_tenant()
    assert scans_dir() == tmp_path / "scans"


def test_autoscan_redis_key_is_tenant_scoped() -> None:
    from analitik_importa.redis_store import RedisStore

    store = RedisStore(url="")
    token = bind_tenant(7)
    try:
        assert store.autoscan_key("20261218") == "ai:autoscan:7:20261218"
    finally:
        reset_tenant(token)
    reset_tenant()
    assert store.autoscan_key("20261218") == "ai:autoscan:0:20261218"


def test_page_autoscan_does_not_shadow_settings() -> None:
    from analitik_importa.ui.research import page_autoscan

    assert "settings" not in page_autoscan.__code__.co_varnames
    assert "book" not in page_autoscan.__code__.co_varnames
