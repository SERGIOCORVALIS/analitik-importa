"""Communications sync: storage + mocked channel pullers."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from analitik_importa.communications import CommSyncResult, sync_communications
from analitik_importa.config import Settings
from analitik_importa.storage import Book


def test_threads_from_messages_groups() -> None:
    from analitik_importa.ui.dialogs import _threads_from_messages

    rows = [
        {"thread_id": "a", "external_id": "1", "text": "first", "created_at": "2026-01-01", "author": "x", "id": 1},
        {"thread_id": "a", "external_id": "2", "text": "second", "created_at": "2026-01-02", "author": "y", "id": 2},
        {"thread_id": "b", "external_id": "3", "text": "other", "created_at": "2026-01-03", "author": "z", "id": 3},
    ]
    threads = _threads_from_messages(rows)
    assert len(threads) == 2
    by_id = {t["thread_id"]: t for t in threads}
    assert by_id["a"]["count"] == 2
    assert by_id["a"]["preview"] == "second"


def test_mp_message_review_upsert(tmp_path: Path) -> None:
    b = Book(tmp_path / "comm.db")
    b.upsert_mp_message("ym", "m1", thread_id="t1", text="Привет", direction="in", author="buyer")
    b.upsert_mp_message("ym", "m1", thread_id="t1", text="Привет снова", direction="in", author="buyer")
    msgs = b.mp_messages("ym")
    assert len(msgs) == 1
    assert msgs[0]["text"] == "Привет снова"
    b.upsert_mp_review("avito", "r1", sku="42", rating=5.0, text="Ок", answered=False)
    revs = b.mp_reviews("avito")
    assert len(revs) == 1
    assert revs[0]["rating"] == 5.0
    counts = b.mp_comm_counts()
    assert counts["ym"]["messages"] == 1
    assert counts["avito"]["reviews"] == 1


def test_sync_communications_skips_without_keys(tmp_path: Path) -> None:
    b = Book(tmp_path / "comm2.db")
    s = Settings.model_construct(
        ozon_client_id="",
        ozon_api_key="",
        wb_api_token="",
        ym_campaign_id="",
        ym_api_token="",
        avito_client_id="",
        avito_client_secret="",
        vk_community_token="",
        vk_group_id="",
        aliexpress_app_key="",
        aliexpress_app_secret="",
        aliexpress_access_token="",
    )
    result = sync_communications(b, s)
    assert isinstance(result, CommSyncResult)
    assert result.messages == 0 and result.reviews == 0
    assert any("Мегамаркет" in n for n in result.notes)


def test_sync_communications_ym_mocked(tmp_path: Path) -> None:
    b = Book(tmp_path / "comm3.db")
    s = Settings.model_construct(
        ozon_client_id="",
        ozon_api_key="",
        wb_api_token="",
        ym_campaign_id="123",
        ym_api_token="tok",
        avito_client_id="",
        avito_client_secret="",
        vk_community_token="",
        vk_group_id="",
        aliexpress_app_key="",
        aliexpress_app_secret="",
        aliexpress_access_token="",
    )
    mock_client = MagicMock()
    mock_client.chats.return_value = [{"chatId": 9, "status": "WAITING_FOR_PARTNER"}]
    mock_client.chat_history.return_value = [
        {"messageId": "msg-1", "text": "Где заказ?", "createdAt": "2026-01-01T10:00:00", "sender": "BUYER"}
    ]
    mock_client.goods_feedback.return_value = [
        {
            "feedbackId": "fb-1",
            "createdAt": "2026-01-02T10:00:00",
            "rating": 4,
            "comment": "Норм",
            "reactionStatus": "NEED_REACTION",
            "offer": {"id": "SKU1"},
            "author": {"name": "Иван"},
        }
    ]
    with (
        patch("analitik_importa.clients.ym_seller.YmSellerClient", return_value=mock_client),
        patch("analitik_importa.communications.iter_channel_cabinets", return_value=[(None, s)]),
    ):
        result = sync_communications(b, s)
    assert result.by_channel.get("ym", {}).get("messages", 0) >= 1
    assert result.by_channel.get("ym", {}).get("reviews", 0) >= 1
    assert b.mp_messages("ym")
    assert b.mp_reviews("ym")[0]["sku"] == "SKU1"
