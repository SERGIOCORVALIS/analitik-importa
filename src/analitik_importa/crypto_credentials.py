"""Шифрование ключей кабинетов маркетплейсов (Fernet / AES-128-CBC + HMAC).

Ключ: ``CREDENTIALS_ENCRYPTION_KEY`` (urlsafe base64, 32 байта) или
``CREDENTIALS_ENCRYPTION_KEYS`` — список через запятую, первый шифрует,
остальные только расшифровывают (ротация).

Открытый JSON в ``shops.credentials_json`` читается для миграции и сразу
перешифровывается при следующей записи.
"""

from __future__ import annotations

import json
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

_PREFIX = "enc:v1:"
_TEST_FALLBACK_ENVS = frozenset({"", "dev", "test", "local"})


class CredentialsCryptoError(RuntimeError):
    """Нет ключа или повреждён шифротекст — не отдаём пустые секреты молча."""


def _app_env() -> str:
    return (os.environ.get("APP_ENV") or os.environ.get("ANALITIK_ENV") or "dev").strip().lower()


def _raw_keys() -> list[str]:
    multi = (os.environ.get("CREDENTIALS_ENCRYPTION_KEYS") or "").strip()
    if multi:
        return [part.strip() for part in multi.split(",") if part.strip()]
    single = (os.environ.get("CREDENTIALS_ENCRYPTION_KEY") or "").strip()
    return [single] if single else []


def generate_credentials_key() -> str:
    return Fernet.generate_key().decode("ascii")


def _fernet() -> MultiFernet:
    keys = _raw_keys()
    if not keys:
        raise CredentialsCryptoError(
            "Задайте CREDENTIALS_ENCRYPTION_KEY в окружении "
            "(Fernet.generate_key()). Без ключа секреты магазинов не сохраняются."
        )
    try:
        fernets = [Fernet(k.encode("ascii") if isinstance(k, str) else k) for k in keys]
    except (ValueError, TypeError) as exc:
        raise CredentialsCryptoError(
            "CREDENTIALS_ENCRYPTION_KEY должен быть ключом Fernet (urlsafe base64)."
        ) from exc
    return MultiFernet(fernets)


def encryption_configured() -> bool:
    return bool(_raw_keys())


def encrypt_credentials(credentials: dict[str, Any] | None) -> str:
    payload = json.dumps(credentials or {}, ensure_ascii=False, separators=(",", ":"))
    token = _fernet().encrypt(payload.encode("utf-8")).decode("ascii")
    return f"{_PREFIX}{token}"


def decrypt_credentials(stored: str | None) -> dict[str, Any]:
    raw = (stored or "").strip()
    if not raw:
        return {}
    if raw.startswith(_PREFIX):
        token = raw[len(_PREFIX) :].encode("ascii")
        try:
            plain = _fernet().decrypt(token)
        except InvalidToken as exc:
            raise CredentialsCryptoError(
                "Не удалось расшифровать ключи магазина. Проверьте CREDENTIALS_ENCRYPTION_KEY "
                "и CREDENTIALS_ENCRYPTION_KEYS (ротация)."
            ) from exc
        data = json.loads(plain.decode("utf-8"))
        if not isinstance(data, dict):
            raise CredentialsCryptoError("Расшифрованные ключи магазина имеют неверный формат.")
        return data
    # Legacy plaintext JSON (до шифрования).
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CredentialsCryptoError("credentials_json повреждён и не является JSON.") from exc
    if not isinstance(data, dict):
        return {}
    return data


def mask_secret(value: str | None) -> str:
    text = str(value or "")
    if not text:
        return ""
    if len(text) <= 4:
        return "••••"
    return f"••••{text[-4:]}"


def mask_credentials(credentials: dict[str, Any] | None, *, secret_keys: set[str] | None = None) -> dict[str, str]:
    """Маска для UI: секреты не отдаём целиком."""
    secret_keys = secret_keys or set()
    out: dict[str, str] = {}
    for key, value in (credentials or {}).items():
        text = str(value or "")
        if key in secret_keys or key.endswith(("_key", "_secret", "_token")):
            out[key] = mask_secret(text)
        else:
            out[key] = text
    return out


def require_encryption_for_write() -> None:
    """Прод без ключа — отказ. Dev/test могут стартовать, но запись ключей всё равно требует ключ."""
    if encryption_configured():
        return
    env = _app_env()
    if env in _TEST_FALLBACK_ENVS:
        raise CredentialsCryptoError(
            "CREDENTIALS_ENCRYPTION_KEY не задан. Для dev/test положите ключ Fernet в окружение."
        )
    raise CredentialsCryptoError(
        "CREDENTIALS_ENCRYPTION_KEY обязателен в production. Секреты магазинов не пишем открытым текстом."
    )
