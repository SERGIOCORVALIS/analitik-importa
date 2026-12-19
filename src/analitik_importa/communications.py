"""Pull marketplace buyer messages + product reviews into SQLite (mp_messages / mp_reviews).

Megamarket: no public Seller API for chats/reviews — skipped intentionally.
eBay / Amazon: excluded by product decision (no full seller inbox/reviews feed in our stack).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from analitik_importa.config import Settings, get_settings
from analitik_importa.shop_credentials import channel_has_env_keys, iter_channel_cabinets
from analitik_importa.storage import Book

# Channels that have a documented read API for messages and/or reviews.
COMM_CHANNELS = ("ozon", "wb", "ym", "avito", "vk", "aliexpress")
COMM_LABELS = {
    "ozon": "Ozon",
    "wb": "Wildberries",
    "ym": "Яндекс.Маркет",
    "avito": "Авито",
    "vk": "ВКонтакте",
    "aliexpress": "AliExpress",
    "mega": "Мегамаркет",
}

# Shown in UI but never synced — Partner API has assortment/orders only.
COMM_UNSUPPORTED = {
    "mega": "У Мегамаркета нет Seller API для чатов и отзывов — только кабинет «Общение».",
}


@dataclass
class CommSyncResult:
    messages: int = 0
    reviews: int = 0
    by_channel: dict[str, dict[str, int]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _ym_rating(fb: dict[str, Any]) -> float | None:
    stats = fb.get("statistics") if isinstance(fb.get("statistics"), dict) else {}
    raw = stats.get("rating") if stats.get("rating") is not None else fb.get("rating")
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _ym_review_text(fb: dict[str, Any]) -> str:
    desc = fb.get("description") if isinstance(fb.get("description"), dict) else {}
    return str(desc.get("comment") or fb.get("comment") or fb.get("text") or "")[:4000]


def _ts(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        # WB / Avito often use ms or seconds
        n = int(value)
        if n > 10_000_000_000:
            n //= 1000
        try:
            return datetime.utcfromtimestamp(n).isoformat(timespec="seconds")
        except (OSError, ValueError, OverflowError):
            return str(value)
    return str(value)[:32]


def _pull_ozon(book: Book, settings: Settings) -> tuple[int, int]:
    from analitik_importa.clients.ozon_seller import OzonSellerClient

    client = OzonSellerClient(settings)
    msg_n = rev_n = 0
    for chat in client.chat_list(limit=30)[:30]:
        chat_id = str(chat.get("chat_id") or chat.get("id") or "")
        if not chat_id:
            continue
        try:
            history = client.chat_history(chat_id, limit=40)
        except Exception:
            last = chat.get("last_message") or {}
            history = [last] if isinstance(last, dict) and last else []
        for m in history:
            mid = str(m.get("message_id") or m.get("id") or f"{chat_id}:{m.get('created_at') or m.get('created')}")
            text = str(m.get("text") or m.get("data") or "")
            if not mid or not text:
                continue
            user_type = str(m.get("user_type") or m.get("user", {}).get("type") or "")
            direction = "out" if "Seller" in user_type or user_type.lower() == "seller" else "in"
            book.upsert_mp_message(
                "ozon",
                mid,
                thread_id=chat_id,
                created_at=_ts(m.get("created_at") or m.get("created")),
                direction=direction,
                author=str(m.get("user", {}).get("id") or user_type or ""),
                text=text[:4000],
                meta={"chat_id": chat_id},
            )
            msg_n += 1
    for rev in client.review_list(limit=100):
        rid = str(rev.get("id") or rev.get("review_id") or "")
        if not rid:
            continue
        book.upsert_mp_review(
            "ozon",
            rid,
            created_at=_ts(rev.get("published_at") or rev.get("created_at")),
            sku=str(rev.get("sku") or rev.get("offer_id") or ""),
            rating=float(rev["rating"]) if rev.get("rating") is not None else None,
            text=str(rev.get("text") or rev.get("comment") or "")[:4000],
            author=str(rev.get("order_status") or ""),
            answered=str(rev.get("status") or "").upper() in {"PROCESSED", "ANSWERED"},
            meta={"photos": rev.get("photos") or []},
        )
        rev_n += 1
    return msg_n, rev_n


def _pull_wb(book: Book, settings: Settings) -> tuple[int, int]:
    from analitik_importa.clients.wb_seller import WbSellerClient

    client = WbSellerClient(settings)
    msg_n = rev_n = 0
    for chat in client.seller_chats()[:40]:
        chat_id = str(chat.get("chatID") or chat.get("chatId") or chat.get("id") or "")
        last = chat.get("lastMessage") or {}
        text = str((last.get("text") if isinstance(last, dict) else "") or chat.get("clientName") or "")
        mid = str(
            (last.get("addTimestamp") if isinstance(last, dict) else None)
            or f"{chat_id}:last"
        )
        if chat_id:
            book.upsert_mp_message(
                "wb",
                mid,
                thread_id=chat_id,
                created_at=_ts(last.get("addTimestamp") if isinstance(last, dict) else None),
                direction="in",
                author=str(chat.get("clientName") or ""),
                text=text[:4000] or f"Чат {chat_id}",
                meta={"goodCard": chat.get("goodCard")},
            )
            msg_n += 1
    for answered in (False, True):
        for fb in client.feedbacks(is_answered=answered, take=100, skip=0)[:100]:
            rid = str(fb.get("id") or "")
            if not rid:
                continue
            product = fb.get("productDetails") or fb.get("product") or {}
            book.upsert_mp_review(
                "wb",
                rid,
                created_at=_ts(fb.get("createdDate") or fb.get("date")),
                sku=str(product.get("supplierArticle") or product.get("nmId") or fb.get("nmId") or ""),
                rating=float(fb["productValuation"]) if fb.get("productValuation") is not None else None,
                text=str(fb.get("text") or fb.get("pros") or "")[:4000],
                author=str(fb.get("userName") or ""),
                answered=bool(fb.get("answer") or answered),
                meta={"nmId": product.get("nmId") or fb.get("nmId")},
            )
            rev_n += 1
    return msg_n, rev_n


def _pull_ym(book: Book, settings: Settings) -> tuple[int, int]:
    from analitik_importa.clients.ym_seller import YmSellerClient

    client = YmSellerClient(settings)
    msg_n = rev_n = 0
    for chat in client.chats(limit=20)[:20]:
        chat_id = str(chat.get("chatId") or chat.get("id") or "")
        if not chat_id:
            continue
        try:
            history = client.chat_history(chat_id, limit=40)
        except Exception:
            history = []
        if not history:
            book.upsert_mp_message(
                "ym",
                f"{chat_id}:meta",
                thread_id=chat_id,
                created_at=_ts(chat.get("updatedAt") or chat.get("createdAt")),
                direction="in",
                author="",
                text=str(chat.get("status") or f"Чат {chat_id}"),
                meta={"context": chat.get("context")},
            )
            msg_n += 1
        for m in history:
            mid = str(m.get("messageId") or m.get("id") or f"{chat_id}:{m.get('createdAt')}")
            text = str(m.get("message") or m.get("text") or "")
            if not mid:
                continue
            sender = str(m.get("sender") or m.get("author") or "")
            direction = "out" if "PARTNER" in sender.upper() or "SHOP" in sender.upper() else "in"
            book.upsert_mp_message(
                "ym",
                mid,
                thread_id=chat_id,
                created_at=_ts(m.get("createdAt")),
                direction=direction,
                author=sender,
                text=text[:4000],
            )
            msg_n += 1
    for fb in client.goods_feedback(limit=50)[:50]:
        rid = str(fb.get("feedbackId") or fb.get("id") or "")
        if not rid:
            continue
        book.upsert_mp_review(
            "ym",
            rid,
            created_at=_ts(fb.get("createdAt")),
            sku=str((fb.get("offer") or {}).get("id") or fb.get("offerId") or ""),
            rating=_ym_rating(fb),
            text=_ym_review_text(fb),
            author=str((fb.get("author") or {}).get("name") or ""),
            answered=str(fb.get("reactionStatus") or "") != "NEED_REACTION",
            meta={"identifiers": fb.get("identifiers")},
        )
        rev_n += 1
    return msg_n, rev_n


def _pull_avito(book: Book, settings: Settings) -> tuple[int, int]:
    from analitik_importa.clients.avito_seller import AvitoSellerClient

    client = AvitoSellerClient(settings)
    msg_n = rev_n = 0
    for chat in client.messenger_chats(limit=40)[:40]:
        chat_id = str(chat.get("id") or "")
        if not chat_id:
            continue
        try:
            messages = client.messenger_messages(chat_id, limit=30)
        except Exception:
            last = chat.get("last_message") or {}
            messages = [last] if isinstance(last, dict) else []
        for m in messages:
            mid = str(m.get("id") or f"{chat_id}:{m.get('created')}")
            content = m.get("content") if isinstance(m.get("content"), dict) else {}
            text = str(content.get("text") or m.get("text") or "")
            direction = "out" if str(m.get("direction") or "") == "out" else "in"
            book.upsert_mp_message(
                "avito",
                mid,
                thread_id=chat_id,
                created_at=_ts(m.get("created")),
                direction=direction,
                author=str(m.get("author_id") or ""),
                text=text[:4000],
                meta={"item": (chat.get("context") or {}).get("value") if isinstance(chat.get("context"), dict) else None},
            )
            msg_n += 1
    for rev in client.reviews(offset=0, limit=40)[:40]:
        rid = str(rev.get("id") or rev.get("reviewId") or "")
        if not rid:
            continue
        item = rev.get("item") if isinstance(rev.get("item"), dict) else {}
        book.upsert_mp_review(
            "avito",
            rid,
            created_at=_ts(rev.get("createdAt") or rev.get("created_at")),
            sku=str(item.get("id") or ""),
            rating=float(rev["score"]) if rev.get("score") is not None else None,
            text=str(rev.get("text") or "")[:4000],
            author=str((rev.get("sender") or {}).get("name") or ""),
            answered=bool(rev.get("answer")),
            meta={"stage": rev.get("stage")},
        )
        rev_n += 1
    return msg_n, rev_n


def _pull_vk(book: Book, settings: Settings) -> tuple[int, int]:
    from analitik_importa.clients.vk_seller import VkSellerClient

    client = VkSellerClient(settings)
    msg_n = rev_n = 0
    for item in client.conversations(count=30)[:30]:
        conv = item.get("conversation") if isinstance(item.get("conversation"), dict) else item
        peer = (conv.get("peer") or {}) if isinstance(conv, dict) else {}
        peer_id = int(peer.get("id") or 0)
        if not peer_id:
            continue
        try:
            history = client.history(peer_id, count=30)
        except Exception:
            last = item.get("last_message") if isinstance(item.get("last_message"), dict) else {}
            history = [last] if last else []
        for m in history:
            mid = str(m.get("id") or f"{peer_id}:{m.get('date')}")
            book.upsert_mp_message(
                "vk",
                mid,
                thread_id=str(peer_id),
                created_at=_ts(m.get("date")),
                direction="out" if int(m.get("out") or 0) == 1 else "in",
                author=str(m.get("from_id") or ""),
                text=str(m.get("text") or "")[:4000],
            )
            msg_n += 1
    for rev in client.community_reviews(limit=50)[:50]:
        rid = str(rev.get("id") or rev.get("review_id") or "")
        if not rid:
            continue
        book.upsert_mp_review(
            "vk",
            rid,
            created_at=_ts(rev.get("date") or rev.get("created")),
            sku=str(rev.get("item_id") or ""),
            rating=float(rev["mark"]) if rev.get("mark") is not None else (float(rev["rating"]) if rev.get("rating") is not None else None),
            text=str(rev.get("comment") or rev.get("text") or "")[:4000],
            author=str(rev.get("user_id") or ""),
            answered=bool(rev.get("comments")),
            meta={"item_id": rev.get("item_id")},
        )
        rev_n += 1
    return msg_n, rev_n


def _pull_aliexpress(book: Book, settings: Settings) -> tuple[int, int]:
    from analitik_importa.clients.aliexpress_seller import AliexpressSellerClient

    client = AliexpressSellerClient(settings)
    msg_n = rev_n = 0
    for rel in client.message_relations(current_page=1, page_size=20)[:20]:
        rid = str(rel.get("channel_id") or rel.get("relation_id") or rel.get("child_id") or rel.get("buyer_login_id") or "")
        if not rid:
            continue
        book.upsert_mp_message(
            "aliexpress",
            rid,
            thread_id=str(rel.get("channel_id") or rid),
            created_at=_ts(rel.get("message_time") or rel.get("gmt_create")),
            direction="in",
            author=str(rel.get("other_name") or rel.get("buyer_login_id") or ""),
            text=str(rel.get("last_message_content") or rel.get("content") or f"Диалог {rid}")[:4000],
            meta={"raw_keys": list(rel.keys())[:12]},
        )
        msg_n += 1
    # Evaluations need parent order ids — skip empty rather than invent.
    return msg_n, rev_n


_PULLERS: dict[str, Callable[[Book, Settings], tuple[int, int]]] = {
    "ozon": _pull_ozon,
    "wb": _pull_wb,
    "ym": _pull_ym,
    "avito": _pull_avito,
    "vk": _pull_vk,
    "aliexpress": _pull_aliexpress,
}


def _settings_has_comm_keys(s: Settings, channel: str) -> bool:
    if channel in ("ozon", "wb", "ym", "avito"):
        return channel_has_env_keys(s, channel)
    if channel == "vk":
        return bool((s.vk_community_token or "").strip() and (s.vk_group_id or "").strip())
    if channel == "aliexpress":
        return bool(
            (s.aliexpress_app_key or "").strip()
            and (s.aliexpress_app_secret or "").strip()
            and (s.aliexpress_access_token or "").strip()
        )
    return False


def sync_communications(
    book: Book | None = None,
    settings: Settings | None = None,
) -> CommSyncResult:
    """Fetch messages/reviews for every channel that has keys; accumulate errors, never invent rows."""
    s = settings or get_settings()
    b = book or Book()
    result = CommSyncResult()
    for ch, note in COMM_UNSUPPORTED.items():
        result.notes.append(f"{COMM_LABELS.get(ch, ch)}: {note}")

    for channel in COMM_CHANNELS:
        puller = _PULLERS[channel]
        cabinets: list[tuple[Any, Settings]] = []
        if channel in ("ozon", "wb", "ym", "avito", "vk", "aliexpress"):
            cabinets = list(iter_channel_cabinets(s, channel, b))
        elif _settings_has_comm_keys(s, channel):
            cabinets = [(None, s)]
        if not cabinets:
            result.by_channel[channel] = {"messages": 0, "reviews": 0}
            continue
        ch_msg = ch_rev = 0
        for _shop, cab_settings in cabinets:
            if not _settings_has_comm_keys(cab_settings, channel):
                continue
            try:
                m, r = puller(b, cab_settings)
                ch_msg += m
                ch_rev += r
            except Exception as exc:
                result.errors.append(f"{COMM_LABELS.get(channel, channel)}: {exc}")
        result.by_channel[channel] = {"messages": ch_msg, "reviews": ch_rev}
        result.messages += ch_msg
        result.reviews += ch_rev
    return result
