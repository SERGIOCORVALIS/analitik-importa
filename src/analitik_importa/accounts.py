"""Аккаунты, тарифы и сессии (расчёт на ~1.5M пользователей).

Хранение — SQLite с индексами по email / token_hash / user_id / expires_at.
Запросы точечные (по PRIMARY KEY / UNIQUE), без полных сканов таблицы users.
Сессия: случайный токен → SHA-256 в БД (сам токен только в cookie/session_state).
Биллинг: живой эквайер ЮKassa при ключах; stub только вне prod и не выдаёт себя за оплату.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

# ---- тарифы -----------------------------------------------------------------

TRIAL_DAYS = 14

PLANS: dict[str, dict[str, Any]] = {
    "trial": {
        "id": "trial",
        "name": "Пробный период",
        "price_rub": 0,
        "period": "once",
        "days": TRIAL_DAYS,
        "description": f"Бесплатно {TRIAL_DAYS} дней после регистрации",
    },
    "starter": {
        "id": "starter",
        "name": "Старт",
        "price_rub": 1990,
        "period": "month",
        "days": 30,
        "description": "До 3 магазинов, базовая аналитика",
    },
    "pro": {
        "id": "pro",
        "name": "Про",
        "price_rub": 4990,
        "period": "month",
        "days": 30,
        "description": "До 15 магазинов, реклама и диалоги",
    },
    "business": {
        "id": "business",
        "name": "Бизнес",
        "price_rub": 12990,
        "period": "month",
        "days": 30,
        "description": "Без лимита магазинов, приоритетная поддержка",
    },
}

PAID_PLAN_IDS = ("starter", "pro", "business")

# Истёкший trial/тариф оставляет вход, оплату, аккаунт, помощь и юр. страницы.
PAYWALL_ALLOWED_PATHS = frozenset({"account", "billing", "help", "privacy", "agreement"})

# None = без лимита. Trial совпадает со «Старт», чтобы не плодить скрытый безлимит.
PLAN_SHOP_LIMITS: dict[str, int | None] = {
    "trial": 3,
    "starter": 3,
    "pro": 15,
    "business": None,
}


def shop_limit_for_plan(plan_id: str) -> int | None:
    if plan_id not in PLAN_SHOP_LIMITS:
        return PLAN_SHOP_LIMITS["trial"]
    return PLAN_SHOP_LIMITS[plan_id]


def plan_list() -> list[dict[str, Any]]:
    return [dict(PLANS[k]) for k in ("trial", "starter", "pro", "business")]


# ---- пароли / токены --------------------------------------------------------

_PBKDF2_ROUNDS = 210_000
_SALT_BYTES = 16
MIN_PASSWORD_LENGTH = 10


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """PBKDF2-SHA256 → строка `pbkdf2$rounds$salt_hex$hash_hex`."""
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Пароль не короче {MIN_PASSWORD_LENGTH} символов")
    salt = salt or secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2${_PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds_s, salt_hex, hash_hex = stored.split("$", 3)
    except ValueError:
        return False
    if algo != "pbkdf2":
        return False
    try:
        rounds = int(rounds_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(digest, expected)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now()


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


@dataclass(frozen=True)
class AccessState:
    """Состояние доступа текущего посетителя."""

    mode: str  # "demo" | "authenticated" | "guest" | "expired" | "legacy"
    user: dict[str, Any] | None = None
    plan_id: str | None = None
    plan_expires_at: str | None = None
    message: str = ""

    @property
    def can_use_app(self) -> bool:
        return self.mode in ("demo", "authenticated", "legacy")

    @property
    def is_demo(self) -> bool:
        return self.mode == "demo"

    @property
    def needs_subscribe(self) -> bool:
        return self.mode in ("guest", "expired")


def subscription_active(user: dict[str, Any] | None, *, now: datetime | None = None) -> bool:
    if not user:
        return False
    if int(user.get("is_active") or 0) != 1:
        return False
    exp = parse_iso(user.get("plan_expires_at"))
    if exp is None:
        return False
    return exp >= (now or _now())


def access_from_user(user: dict[str, Any] | None, *, demo: bool = False, legacy_open: bool = False) -> AccessState:
    if demo:
        return AccessState(mode="demo", message="Демо-режим — данные демонстрационные")
    if user and subscription_active(user):
        return AccessState(
            mode="authenticated",
            user=user,
            plan_id=str(user.get("plan_id") or ""),
            plan_expires_at=str(user.get("plan_expires_at") or ""),
        )
    if user:
        return AccessState(
            mode="expired",
            user=user,
            plan_id=str(user.get("plan_id") or ""),
            plan_expires_at=str(user.get("plan_expires_at") or ""),
            message="Подписка истекла — выберите тариф",
        )
    if legacy_open:
        return AccessState(mode="legacy", message="Локальный режим без аккаунтов")
    return AccessState(mode="guest", message="Войдите или зарегистрируйтесь")


def trial_expires_at(*, now: datetime | None = None) -> str:
    return _iso((now or _now()) + timedelta(days=TRIAL_DAYS))


def register_user(
    book: Any,
    *,
    email: str,
    password: str,
    name: str = "",
    accepted_consents: dict[str, bool],
    ip_address: str = "",
    user_agent: str = "",
    demo: bool = False,
    cross_border_applicable: bool = True,
) -> dict[str, Any]:
    """Регистрация с обязательными согласиями 152-ФЗ. В демо — отказ (ПДн не собираем)."""
    from analitik_importa.privacy import (
        CROSS_BORDER_APPLICABLE_DEFAULT,
        build_consent_rows,
        consents_ok,
        registration_blocked_reason,
    )

    if demo:
        raise ValueError("В демо-режиме регистрация с персональными данными недоступна")
    cb = cross_border_applicable if cross_border_applicable is not None else CROSS_BORDER_APPLICABLE_DEFAULT
    reason = registration_blocked_reason(accepted_consents, demo=False, cross_border_applicable=cb)
    if reason:
        raise ValueError(reason)
    if not consents_ok(accepted_consents, cross_border_applicable=cb):
        raise ValueError("Не все обязательные согласия отмечены")
    if book.get_user_by_email(email):
        raise ValueError("Пользователь с таким email уже зарегистрирован")
    pwd_hash = hash_password(password)
    # user_id в строках согласий проставит create_user_with_consents
    rows = build_consent_rows(
        0,
        accepted_consents,
        ip_address=ip_address,
        user_agent=user_agent,
        cross_border_applicable=cb,
    )
    uid = book.create_user_with_consents(
        email,
        pwd_hash,
        name=name,
        plan_id="trial",
        plan_expires_at=trial_expires_at(),
        consent_rows=rows,
    )
    user = book.get_user(uid)
    assert user is not None
    return user


def change_user_password(
    book: Any,
    *,
    user_id: int,
    current_password: str,
    new_password: str,
    new_password2: str,
) -> None:
    """Смена пароля в кабинете: все сессии сбрасываются, вызывающий логинит заново."""
    user = book.get_user(int(user_id))
    if not user or not verify_password(current_password or "", user.get("password_hash") or ""):
        raise ValueError("Неверный текущий пароль.")
    if len(new_password or "") < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Пароль не короче {MIN_PASSWORD_LENGTH} символов.")
    if new_password != new_password2:
        raise ValueError("Пароли не совпадают.")
    book.update_user_password(int(user_id), hash_password(new_password))
    from analitik_importa.landing_api import revoke_user_sessions

    revoke_user_sessions(book, int(user_id))
