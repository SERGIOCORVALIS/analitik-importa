"""Доступ сотрудника поддержки: роль ``staff`` на аккаунте, действия в audit log."""

from __future__ import annotations

import hmac
import os
from typing import Any


def user_is_staff(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    return str(user.get("role") or "").strip().lower() == "staff"


def staff_emails_from_env() -> frozenset[str]:
    raw = (os.environ.get("STAFF_EMAILS") or "").strip()
    return frozenset(part.strip().lower() for part in raw.split(",") if part.strip())


def promote_configured_staff(book: Any) -> None:
    """STAFF_EMAILS=a@x,b@y — выдаёт роль staff существующим аккаунтам."""
    for email in staff_emails_from_env():
        user = book.get_user_by_email(email)
        if user and not user_is_staff(user):
            book.set_user_role(int(user["id"]), "staff")


def staff_key_matches(provided: str, expected: str) -> bool:
    """Совместимость со старыми тестами; прод-вход сотрудника — только роль staff."""
    left = (provided or "").strip().encode("utf-8")
    right = (expected or "").strip().encode("utf-8")
    if not right:
        return False
    if len(left) != len(right):
        hmac.compare_digest(right, right)
        return False
    return hmac.compare_digest(left, right)


def record_staff_reply(book: Any, *, user_id: int, ok: bool, actor_id: int | None = None) -> None:
    actor = f"staff:{actor_id}" if actor_id is not None else "staff"
    book.add_staff_audit(
        actor=actor,
        action="support_reply" if ok else "support_reply_denied",
        user_id=int(user_id),
        detail="ok" if ok else "denied",
    )
