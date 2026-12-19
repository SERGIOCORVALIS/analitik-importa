"""Sync runs + channel status without live marketplace calls."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from analitik_importa.config import Settings
from analitik_importa.inventory import MpSnapshot
from analitik_importa.storage import Book
from analitik_importa.sync_service import build_channel_status_map, run_sync


def test_build_and_persist_sync(tmp_path: Path) -> None:
    b = Book(tmp_path / "sync.db")
    s = Settings.model_construct(
        ozon_client_id="",
        ozon_api_key="",
        wb_api_token="",
        ym_campaign_id="",
        ym_api_token="",
        sales_window_days=30,
    )
    snap = MpSnapshot(window_days=30)
    snap.connected = {"ozon": False, "wb": False, "ym": False}

    with (
        patch("analitik_importa.sync_service.collect_snapshot", return_value=snap),
        patch("analitik_importa.sync_service.collect_orders_data", return_value=[]),
        patch("analitik_importa.communications.sync_communications") as comm_mock,
    ):
        from analitik_importa.communications import CommSyncResult

        comm_mock.return_value = CommSyncResult()
        result = run_sync(b, s, window_days=7, pull_orders=True)

    assert result.run_id >= 1
    assert result.status in {"ok", "partial", "error"}
    latest = b.latest_sync_run()
    assert latest and latest["id"] == result.run_id
    statuses = {r["channel"]: r["state"] for r in b.channel_statuses()}
    assert statuses.get("ozon") == "disconnected"
    assert statuses.get("aliexpress") == "not_implemented"
    assert statuses.get("ebay") == "niche_only"
    assert statuses.get("site") == "live"


def test_build_channel_status_live_when_connected(tmp_path: Path) -> None:
    b = Book(tmp_path / "st.db")
    s = Settings.model_construct(
        ozon_client_id="1",
        ozon_api_key="2",
        wb_api_token="",
        ym_campaign_id="",
        ym_api_token="",
    )
    snap = MpSnapshot(window_days=30)
    snap.connected = {"ozon": True, "wb": False, "ym": False}
    m = build_channel_status_map(s, b, snap)
    assert m["ozon"]["state"] == "live"
    assert m["mega"]["state"] == "disconnected"
    assert m["amazon"]["state"] == "niche_only"
