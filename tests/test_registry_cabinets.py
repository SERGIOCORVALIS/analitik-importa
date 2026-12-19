"""Кабинеты арендатора: реклама, диалоги и статусы главной берутся из реестра магазинов."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from analitik_importa.accounts import register_user
from analitik_importa.clients.channel_ads import collect_channel_ads
from analitik_importa.communications import sync_communications
from analitik_importa.config import Settings
from analitik_importa.privacy import active_consents
from analitik_importa.shop_credentials import (
    iter_ozon_performance_cabinets,
    settings_for_cabinet,
    settings_for_channel,
)
from analitik_importa.storage import Book
from analitik_importa.sync_service import merge_channel_status_rows


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def _tenant(tmp_path: Path, email: str) -> tuple[Book, int]:
    book = Book(tmp_path / f"{email}.db")
    user = register_user(book, email=email, password="secret1234", accepted_consents=_consents())
    uid = int(user["id"])
    return book.for_user(uid), uid


def test_ozon_ads_follow_shop_registry_not_blank_settings(tmp_path: Path) -> None:
    tenant, uid = _tenant(tmp_path, "ads-reg@ex.com")
    stripped = settings_for_cabinet(
        Settings(
            ozon_client_id="env-id",
            ozon_api_key="env-key",
            ozon_perf_client_id="env-perf",
            ozon_perf_client_secret="env-secret",
            saas_mode=False,
            use_api_stubs=True,
        ),
        uid,
    )
    assert stripped.ozon_perf_client_id == ""
    assert iter_ozon_performance_cabinets(stripped, tenant) == []
    tenant.add_shop(
        "Ozon Ads",
        "ozon",
        credentials={
            "ozon_client_id": "cid",
            "ozon_api_key": "akey",
            "ozon_perf_client_id": "shop-perf",
            "ozon_perf_client_secret": "shop-secret",
        },
        status="connected",
        user_id=uid,
    )
    overlay = settings_for_channel(stripped, tenant, "ozon")
    assert overlay.ozon_perf_client_id == "shop-perf"
    statuses = collect_channel_ads(stripped, tenant, days=7, demo_if_empty=False)
    ozon = next(row for row in statuses if row.channel == "ozon")
    assert ozon.connected is True
    assert ozon.is_demo is False
    assert ozon.rows == []


def test_vk_communications_use_registry_shop(tmp_path: Path) -> None:
    tenant, uid = _tenant(tmp_path, "vk-reg@ex.com")
    stripped = Settings(
        vk_community_token="",
        vk_group_id="",
        saas_mode=False,
        use_api_stubs=False,
    )
    tenant.add_shop(
        "VK shop",
        "vk",
        credentials={"vk_community_token": "vk-token", "vk_group_id": "123"},
        status="connected",
        user_id=uid,
    )
    mock_client = MagicMock()
    mock_client.conversations.return_value = [
        {
            "conversation": {"peer": {"id": 10}},
            "last_message": {"id": 1, "text": "Здравствуйте", "date": 1, "from_id": 10, "out": 0},
        }
    ]
    mock_client.history.return_value = [
        {"id": 1, "text": "Здравствуйте", "date": 1, "from_id": 10, "out": 0}
    ]
    mock_client.community_reviews.return_value = []
    with patch("analitik_importa.clients.vk_seller.VkSellerClient", return_value=mock_client):
        result = sync_communications(tenant, stripped)
    assert result.by_channel.get("vk", {}).get("messages", 0) >= 1
    assert tenant.mp_messages("vk")


def test_home_status_drops_stale_live_without_shop() -> None:
    stored = {
        "ozon": {
            "channel": "ozon",
            "state": "live",
            "detail": "снимок",
            "shop_names": "Старый Ozon",
        }
    }
    built = {
        "ozon": {
            "state": "disconnected",
            "detail": "Нет ключей / магазинов",
            "shop_names": "",
        }
    }
    rows = merge_channel_status_rows(stored, built, ("ozon",))
    assert rows[0]["state"] == "disconnected"


def test_home_status_keeps_last_live_when_shop_still_connected() -> None:
    stored = {
        "ozon": {
            "channel": "ozon",
            "state": "live",
            "detail": "Данные в снимке остатков/продаж",
            "shop_names": "Ozon A",
        }
    }
    built = {
        "ozon": {
            "state": "keys_only",
            "detail": "Ключи есть, но в последнем снимке канал не подключён",
            "shop_names": "Ozon A",
        }
    }
    rows = merge_channel_status_rows(stored, built, ("ozon",))
    assert rows[0]["state"] == "live"
    assert rows[0]["shop_names"] == "Ozon A"
