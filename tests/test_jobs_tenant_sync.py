"""Фоновый sync арендаторов и статусы каналов из реестра магазинов."""

from __future__ import annotations

from pathlib import Path

from analitik_importa.accounts import register_user
from analitik_importa.cabinet_settings import settings_for_tenant
from analitik_importa.clients.channel_cabinets import channel_snapshot
from analitik_importa.config import Settings
from analitik_importa.jobs import sync_tenant_batch, tick
from analitik_importa.privacy import active_consents
from analitik_importa.redis_store import reset_redis_for_tests
from analitik_importa.shop_credentials import cabinet_channel_connected, settings_for_cabinet
from analitik_importa.storage import Book
from analitik_importa.sync_service import SyncResult
from analitik_importa.tenant import reset_tenant


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def test_settings_for_tenant_overlays_prefs_and_strips_seller_keys(tmp_path: Path) -> None:
    book = Book(tmp_path / "prefs-jobs.db")
    user = register_user(book, email="prefs-jobs@ex.com", password="secret1234", accepted_consents=_consents())
    uid = int(user["id"])
    scoped = book.for_user(uid)
    scoped.upsert_tenant_settings({"SALES_WINDOW_DAYS": 14, "TAX_MODE": "npd"})
    base = Settings.model_construct(
        ozon_api_key="env-secret",
        sales_window_days=30,
        tax_mode="usn6",
        saas_mode=False,
    )
    loaded = settings_for_tenant(scoped, uid, base=base)
    assert loaded.ozon_api_key == ""
    assert loaded.sales_window_days == 14
    assert loaded.tax_mode == "npd"
    assert settings_for_cabinet(base, 0).ozon_api_key == "env-secret"


def test_channel_chips_follow_registry_not_blank_env(tmp_path: Path) -> None:
    book = Book(tmp_path / "chips.db")
    user = register_user(book, email="chips@ex.com", password="secret1234", accepted_consents=_consents())
    uid = int(user["id"])
    tenant = book.for_user(uid)
    stripped = Settings.model_construct(ozon_client_id="", ozon_api_key="", wb_api_token="", saas_mode=False)
    assert cabinet_channel_connected(tenant, stripped, "ozon") is False
    assert cabinet_channel_connected(tenant, stripped, "site") is False
    tenant.add_shop(
        "Ozon A",
        "ozon",
        credentials={"ozon_client_id": "1", "ozon_api_key": "k"},
        status="connected",
        user_id=uid,
    )
    tenant.add_shop("Витрина", "site", status="connected", user_id=uid)
    assert cabinet_channel_connected(tenant, stripped, "ozon") is True
    snap = channel_snapshot(stripped, tenant)
    assert snap["ozon"] is True
    assert snap["wb"] is False
    assert snap["site"] is True


def test_jobs_sync_batch_is_bounded_and_tenant_scoped(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("REDIS_URL", "")
    from analitik_importa.config import get_settings

    get_settings.cache_clear()
    reset_redis_for_tests()
    reset_tenant()
    book = Book(tmp_path / "jobs-sync.db")
    user_a = register_user(book, email="sync-a@ex.com", password="secret1234", accepted_consents=_consents())
    user_b = register_user(book, email="sync-b@ex.com", password="secret1234", accepted_consents=_consents())
    user_c = register_user(book, email="sync-c@ex.com", password="secret1234", accepted_consents=_consents())
    uid_a, uid_b, uid_c = int(user_a["id"]), int(user_b["id"]), int(user_c["id"])
    book.for_user(uid_a).add_shop("A", "ozon", credentials={"ozon_api_key": "a"}, status="connected", user_id=uid_a)
    book.for_user(uid_b).add_shop("B", "wb", credentials={"wb_api_token": "b"}, status="connected", user_id=uid_b)
    book.for_user(uid_c).upsert_tenant_settings({"SALES_WINDOW_DAYS": 21})

    seen: list[tuple[int, int]] = []

    def fake_sync(scoped: Book, settings: Settings, *, pull_orders: bool = True) -> SyncResult:
        seen.append((scoped.tenant_id, int(settings.sales_window_days)))
        return SyncResult(run_id=1, status="ok", detail="mock")

    monkeypatch.setattr("analitik_importa.jobs.run_sync", fake_sync)

    first = sync_tenant_batch(book, batch=1)
    assert first["sync_attempted"] == 1
    assert first["sync_ok"] == 1
    assert seen == [(uid_a, int(get_settings().sales_window_days))]

    book.for_user(uid_b).upsert_tenant_settings({"SALES_WINDOW_DAYS": 21})
    second = sync_tenant_batch(book, batch=1)
    assert second["sync_attempted"] == 1
    assert seen[-1] == (uid_b, 21)
    assert uid_c not in {item[0] for item in seen}


def test_jobs_tick_still_expires_without_shops(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("REDIS_URL", "")
    from analitik_importa.config import get_settings

    get_settings.cache_clear()
    reset_redis_for_tests()
    book = Book(tmp_path / "jobs-empty.db")

    def boom(*_args, **_kwargs):
        raise AssertionError("sync must not run without shops")

    monkeypatch.setattr("analitik_importa.jobs.run_sync", boom)
    result = tick(book)
    assert result["sync_attempted"] == 0
    assert result["payments_expired"] == 0
    assert result["sessions_purged"] == 0
