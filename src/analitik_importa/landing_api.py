"""HTTP-agnostic registration / login for the static landing (port 8501).

Creates real SQLite users via ``register_user`` and issues short-lived handoff
tokens so Streamlit can open an authenticated cabinet session without a second
registration form.
"""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from analitik_importa.accounts import (
    _iso,
    _now,
    hash_session_token,
    new_session_token,
    register_user,
    verify_password,
)
from analitik_importa.privacy import (
    CROSS_BORDER_APPLICABLE_DEFAULT,
    active_consents,
    consents_ok,
    registration_blocked_reason,
)


_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
HANDOFF_TTL_MINUTES = 5


def _digits_phone(raw: str) -> str:
    d = re.sub(r"\D", "", raw or "")
    if d.startswith("8") and len(d) == 11:
        d = "7" + d[1:]
    if d and not d.startswith("7"):
        d = "7" + d
    return d[:11]


def _valid_ru_phone(raw: str) -> bool:
    d = _digits_phone(raw)
    return len(d) == 11 and d.startswith("7")


def _normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def issue_cabinet_session(book: Any, user_id: int, *, ttl_sec: int = 30 * 24 * 3600) -> str:
    token = new_session_token()
    expires = _iso(_now() + timedelta(seconds=int(ttl_sec)))
    token_hash = hash_session_token(token)
    book.create_session(int(user_id), token_hash, expires)
    try:
        from analitik_importa.redis_store import get_redis

        get_redis().put_session(token_hash, int(user_id), ttl_sec=int(ttl_sec))
    except Exception:
        pass
    return token


def _issue_handoff(book: Any, user_id: int) -> str:
    token = new_session_token()
    expires = _iso(_now() + timedelta(minutes=HANDOFF_TTL_MINUTES))
    token_hash = hash_session_token(token)
    book.create_session(int(user_id), token_hash, expires)
    try:
        from analitik_importa.redis_store import get_redis

        get_redis().put_session(token_hash, int(user_id), ttl_sec=HANDOFF_TTL_MINUTES * 60)
    except Exception:
        pass
    return token


def _drop_session_hash(book: Any, token_hash: str) -> None:
    try:
        book.delete_session_by_hash(token_hash)
    except Exception:
        pass
    try:
        from analitik_importa.redis_store import get_redis

        get_redis().delete_session(token_hash)
    except Exception:
        pass


def revoke_user_sessions(book: Any, user_id: int) -> None:
    """Снять все SQL-сессии пользователя и соответствующие Redis-ключи."""
    hashes = book.list_session_token_hashes(int(user_id))
    book.delete_sessions_for_user(int(user_id))
    try:
        from analitik_importa.redis_store import get_redis

        store = get_redis()
        for token_hash in hashes:
            store.delete_session(token_hash)
    except Exception:
        pass


def resolve_user_by_session_token(book: Any, token: str) -> dict[str, Any] | None:
    """SQL — источник истины. Redis без живой SQL-сессии не авторизует."""
    raw = (token or "").strip()
    if not raw:
        return None
    token_hash = hash_session_token(raw)
    user = book.user_by_session_token_hash(token_hash)
    if user:
        return user
    try:
        from analitik_importa.redis_store import get_redis

        get_redis().delete_session(token_hash)
    except Exception:
        pass
    return None


def consume_handoff(book: Any, token: str) -> dict[str, Any] | None:
    """Одноразовый handoff: после успеха сессия handoff удаляется."""
    raw = (token or "").strip()
    if not raw:
        return None
    user = resolve_user_by_session_token(book, raw)
    _drop_session_hash(book, hash_session_token(raw))
    return user


def resolve_user_by_handoff(book: Any, token: str) -> dict[str, Any] | None:
    return resolve_user_by_session_token(book, token)


def build_accepted_consents(
    *,
    pd_processing: bool,
    user_agreement: bool,
    privacy_policy: bool,
    cross_border: bool,
    pd_storage: bool | None = None,
    marketing: bool = False,
) -> dict[str, bool]:
    """Map compact landing checkboxes → full consent keys required by 152-ФЗ."""
    storage = bool(pd_storage) if pd_storage is not None else bool(pd_processing)
    accepted: dict[str, bool] = {
        "pd_processing": bool(pd_processing),
        "pd_storage": storage,
        "user_agreement": bool(user_agreement),
        "privacy_policy": bool(privacy_policy),
        "cross_border": bool(cross_border),
        "marketing": bool(marketing),
    }
    # Ensure every active key exists (extras ignored by consents_ok).
    for c in active_consents(cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT):
        accepted.setdefault(c.key, False)
    return accepted


def register_from_landing(
    book: Any,
    *,
    email: str,
    password: str,
    password2: str,
    phone: str = "",
    name: str = "",
    consents: dict[str, bool] | None = None,
    ip_address: str = "",
    user_agent: str = "",
    utm: dict[str, str] | None = None,
    last_utm: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Create account + handoff. Raises ValueError with a user-facing message."""
    email_s = _normalize_email(email)
    phone_s = (phone or "").strip()
    if not email_s or not _EMAIL_RE.match(email_s):
        raise ValueError("Укажите корректный email.")
    if len(password or "") < 10:
        raise ValueError("Пароль не короче 10 символов.")
    if password != password2:
        raise ValueError("Пароли не совпадают.")
    if phone_s and not _valid_ru_phone(phone_s):
        raise ValueError("Телефон неверный — исправьте или очистите поле.")

    raw = consents or {}
    accepted = build_accepted_consents(
        pd_processing=bool(raw.get("pd_processing")),
        pd_storage=bool(raw.get("pd_storage")) if "pd_storage" in raw else None,
        user_agreement=bool(raw.get("user_agreement")),
        privacy_policy=bool(raw.get("privacy_policy")),
        cross_border=bool(raw.get("cross_border")),
        marketing=bool(raw.get("marketing")),
    )
    block = registration_blocked_reason(
        accepted, demo=False, cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT
    )
    if block:
        raise ValueError(block)
    if not consents_ok(accepted, cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT):
        raise ValueError("Отметьте все обязательные согласия (*).")

    display = (name or "").strip()
    if not display and phone_s:
        display = f"тел {_digits_phone(phone_s)}"

    from analitik_importa.staff_access import promote_configured_staff

    user = register_user(
        book,
        email=email_s,
        password=password,
        name=display,
        accepted_consents=accepted,
        ip_address=ip_address or "127.0.0.1",
        user_agent=user_agent or "landing",
        cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT,
    )
    promote_configured_staff(book)
    user = book.get_user(int(user["id"])) or user
    first = sanitize_utm(utm)
    last = sanitize_utm(last_utm)
    if not any(last.values()):
        last = first
    if any(first.values()):
        book.set_user_attribution(
            int(user["id"]),
            utm_source=first["utm_source"],
            utm_medium=first["utm_medium"],
            utm_campaign=first["utm_campaign"],
            utm_content=first["utm_content"],
        )
    if any(last.values()):
        book.set_user_last_attribution(
            int(user["id"]),
            utm_source=last["utm_source"],
            utm_medium=last["utm_medium"],
            utm_campaign=last["utm_campaign"],
            utm_content=last["utm_content"],
        )
    if any(first.values()) or any(last.values()):
        user = book.get_user(int(user["id"])) or user
    handoff = _issue_handoff(book, int(user["id"]))
    session_token = issue_cabinet_session(book, int(user["id"]))
    return {
        "ok": True,
        "email": user["email"],
        "user_id": int(user["id"]),
        "handoff": handoff,
        "session_token": session_token,
    }


def login_from_landing(
    book: Any,
    *,
    email: str,
    password: str,
    last_utm: dict[str, str] | None = None,
) -> dict[str, Any]:
    email_s = _normalize_email(email)
    if not email_s or not _EMAIL_RE.match(email_s):
        raise ValueError("Укажите корректный email.")
    if not (password or ""):
        raise ValueError("Введите пароль.")
    user = book.get_user_by_email(email_s)
    if not user or not verify_password(password or "", user.get("password_hash") or ""):
        raise ValueError("Неверный email или пароль.")
    if int(user.get("is_active") or 0) != 1:
        raise ValueError("Аккаунт отключён. Напишите в поддержку.")
    from analitik_importa.staff_access import promote_configured_staff

    promote_configured_staff(book)
    user = book.get_user(int(user["id"])) or user
    last = sanitize_utm(last_utm)
    if any(last.values()):
        book.set_user_last_attribution(
            int(user["id"]),
            utm_source=last["utm_source"],
            utm_medium=last["utm_medium"],
            utm_campaign=last["utm_campaign"],
            utm_content=last["utm_content"],
        )
        user = book.get_user(int(user["id"])) or user
    handoff = _issue_handoff(book, int(user["id"]))
    session_token = issue_cabinet_session(book, int(user["id"]))
    return {
        "ok": True,
        "email": user["email"],
        "user_id": int(user["id"]),
        "handoff": handoff,
        "session_token": session_token,
    }


ALLOWED_LANDING_EVENTS = frozenset(
    {
        "pageview",
        "cta_register",
        "cta_login",
        "register_open",
        "login_open",
        "pricing_view",
    }
)


def sanitize_utm(raw: dict[str, Any] | None) -> dict[str, str]:
    src = raw or {}
    out: dict[str, str] = {}
    for key in ("utm_source", "utm_medium", "utm_campaign", "utm_content"):
        value = str(src.get(key) or "").strip()
        out[key] = value[:120]
    return out


def record_landing_event(
    book: Any,
    *,
    event: str,
    path: str = "",
    utm: dict[str, Any] | None = None,
) -> int:
    name = (event or "").strip()
    if name not in ALLOWED_LANDING_EVENTS:
        raise ValueError("Неизвестное событие витрины.")
    clean = sanitize_utm(utm)
    return int(
        book.add_landing_event(
            event=name,
            path=(path or "")[:200],
            utm_source=clean["utm_source"],
            utm_medium=clean["utm_medium"],
            utm_campaign=clean["utm_campaign"],
        )
    )
