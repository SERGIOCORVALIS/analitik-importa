"""Экспорт персональных данных субъекта (152-ФЗ). Без секретов и чужих арендаторов."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

_USER_PUBLIC_FIELDS = (
    "id",
    "email",
    "name",
    "plan_id",
    "plan_expires_at",
    "is_active",
    "role",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_content",
    "utm_last_source",
    "utm_last_medium",
    "utm_last_campaign",
    "utm_last_content",
    "created_at",
    "updated_at",
)

_PAYMENT_PUBLIC_FIELDS = (
    "public_id",
    "plan_id",
    "amount_rub",
    "method",
    "status",
    "created_at",
    "updated_at",
    "expires_at",
    "paid_at",
)

_SHOP_PUBLIC_FIELDS = (
    "id",
    "name",
    "channel",
    "status",
    "is_active",
    "note",
    "created",
    "updated",
)


def _pick(row: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    return {key: row.get(key) for key in fields}


def export_user_personal_data(book: Any, user_id: int) -> dict[str, Any]:
    """JSON для скачивания в кабинете. Ключи магазинов и хэши пароля не входят."""
    uid = int(user_id)
    user = book.get_user(uid)
    if not user:
        raise ValueError("Аккаунт не найден.")

    scoped = book.for_user(uid)
    shops = scoped._rows(
        "SELECT id, name, channel, status, is_active, note, created, updated "
        "FROM shops WHERE user_id = ? ORDER BY id",
        (uid,),
    )
    products = scoped._rows(
        "SELECT sku, name, active FROM products WHERE user_id = ? ORDER BY sku",
        (uid,),
    )
    payments = [
        _pick(row, _PAYMENT_PUBLIC_FIELDS)
        for row in book.list_payments_for_user(uid, limit=200)
    ]
    messages = [
        {
            "id": row.get("id"),
            "created_at": row.get("created_at"),
            "body": row.get("body"),
            "email_sent": row.get("email_sent"),
        }
        for row in book.list_support_messages(uid, limit=500)
    ]
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "user": _pick(user, _USER_PUBLIC_FIELDS),
        "consents": book.consents_for_user(uid),
        "sessions": book.list_sessions_for_user(uid, limit=50),
        "payments": payments,
        "shops": [_pick(row, _SHOP_PUBLIC_FIELDS) for row in shops],
        "products": products,
        "tenant_settings": scoped.tenant_settings_map(),
        "support_messages": messages,
    }
