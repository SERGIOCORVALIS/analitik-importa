"""Каркас OAuth/OIDC: Сбер ID и Сбер Бизнес ID (без живых вызовов).

Реальная интеграция включается после выдачи client_id/secret и регистрации
redirect_uri в кабинетах Сбера. Пока — конфиг, URL-builder и заглушка callback.
Документация: developers.sber.ru (Сбер ID / Sber API).
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode


@dataclass(frozen=True)
class SberOAuthConfig:
    """Параметры приложения. Пустые = интеграция выключена."""

    # Сбер ID (B2C / физлица)
    sber_id_client_id: str = ""
    sber_id_client_secret: str = ""
    sber_id_redirect_uri: str = ""
    sber_id_authorize_url: str = "https://id.sber.ru/CSAFront/oidc/authorize.do"
    sber_id_token_url: str = "https://oauth.sber.ru/ru/prod/tokens/v2/oidc"
    sber_id_userinfo_url: str = "https://api.sberbank.ru/ru/prod/sberbankid/v2.1/userInfo"
    sber_id_scope: str = "openid name email mobile"

    # СберБизнес ID (ЮЛ/ИП)
    sber_biz_client_id: str = ""
    sber_biz_client_secret: str = ""
    sber_biz_redirect_uri: str = ""
    sber_biz_authorize_url: str = "https://sbi.sberbank.ru:9443/ic/sso/api/v2/oauth/authorize"
    sber_biz_token_url: str = "https://sbi.sberbank.ru:9443/ic/sso/api/v2/oauth/token"
    sber_biz_userinfo_url: str = "https://sbi.sberbank.ru:9443/ic/sso/api/v2/oauth/user-info"
    sber_biz_scope: str = "openid name email phone_number inn OrgName"

    @classmethod
    def from_env(cls) -> SberOAuthConfig:
        g = os.environ.get
        return cls(
            sber_id_client_id=g("SBER_ID_CLIENT_ID", "").strip(),
            sber_id_client_secret=g("SBER_ID_CLIENT_SECRET", "").strip(),
            sber_id_redirect_uri=g("SBER_ID_REDIRECT_URI", "").strip(),
            sber_biz_client_id=g("SBER_BIZ_CLIENT_ID", "").strip(),
            sber_biz_client_secret=g("SBER_BIZ_CLIENT_SECRET", "").strip(),
            sber_biz_redirect_uri=g("SBER_BIZ_REDIRECT_URI", "").strip(),
        )

    def sber_id_ready(self) -> bool:
        return bool(self.sber_id_client_id and self.sber_id_redirect_uri)

    def sber_biz_ready(self) -> bool:
        return bool(self.sber_biz_client_id and self.sber_biz_redirect_uri)


def new_oidc_state() -> str:
    return secrets.token_urlsafe(32)[:64]


def new_oidc_nonce() -> str:
    return secrets.token_urlsafe(24)[:48]


def build_sber_id_authorize_url(cfg: SberOAuthConfig, *, state: str, nonce: str) -> str:
    if not cfg.sber_id_ready():
        raise RuntimeError("Сбер ID не настроен: задайте SBER_ID_CLIENT_ID и SBER_ID_REDIRECT_URI")
    q = urlencode(
        {
            "response_type": "code",
            "client_type": "PRIVATE",
            "scope": cfg.sber_id_scope,
            "client_id": cfg.sber_id_client_id,
            "state": state,
            "nonce": nonce,
            "redirect_uri": cfg.sber_id_redirect_uri,
        }
    )
    return f"{cfg.sber_id_authorize_url}?{q}"


def build_sber_biz_authorize_url(cfg: SberOAuthConfig, *, state: str, nonce: str) -> str:
    if not cfg.sber_biz_ready():
        raise RuntimeError("СберБизнес ID не настроен: задайте SBER_BIZ_CLIENT_ID и SBER_BIZ_REDIRECT_URI")
    q = urlencode(
        {
            "response_type": "code",
            "client_id": cfg.sber_biz_client_id,
            "scope": cfg.sber_biz_scope,
            "state": state,
            "nonce": nonce,
            "redirect_uri": cfg.sber_biz_redirect_uri,
        }
    )
    return f"{cfg.sber_biz_authorize_url}?{q}"


def map_sber_profile_to_user_fields(profile: dict[str, Any], *, provider: str) -> dict[str, Any]:
    """Маппинг userInfo / id_token claims → поля нашей users-таблицы (без записи в БД)."""
    sub = str(profile.get("sub") or "")
    email = str(profile.get("email") or profile.get("email_address") or "").strip().lower()
    name = str(profile.get("name") or profile.get("given_name") or "").strip()
    phone = str(profile.get("phone_number") or profile.get("mobile") or "")
    return {
        "provider": provider,
        "provider_sub": sub,
        "email": email or (f"{provider}_{sub[:12]}@sber.local" if sub else ""),
        "name": name,
        "phone": phone,
        "org_name": str(profile.get("OrgName") or profile.get("orgFullName") or ""),
        "inn": str(profile.get("inn") or ""),
    }


def exchange_code_stub(*, provider: str, code: str) -> dict[str, Any]:
    """Заглушка обмена code→tokens. Живой HTTP — после выдачи секретов и mTLS/сертификатов."""
    raise NotImplementedError(
        f"Обмен code→token для {provider} отключён до подключения приложения у Сбера "
        f"(получен code={code[:8]}…)."
    )
