"""Единая точка: URL витрины/кабинета и email поддержки из Settings / .env.

Витрина = статический лендинг на :8501 (PUBLIC_LANDING_URL).
Кабинет = Streamlit на :8502 (LANDING_DASHBOARD_URL) — без маркетинговой витрины.
Не хардкодить порты/email в UI-коде — только через эти хелперы.
"""

from __future__ import annotations

from urllib.parse import urlparse

from analitik_importa.config import get_settings

# Дефолты для локальной разработки (перекрываются .env).
DEFAULT_PUBLIC_LANDING_URL = "http://127.0.0.1:8501/"
DEFAULT_DASHBOARD_URL = "http://127.0.0.1:8502"


def resolved_support_email() -> str:
    s = get_settings()
    return (s.support_email or "").strip()


def resolved_dashboard_url() -> str:
    """Кабинет Streamlit. Env: LANDING_DASHBOARD_URL или DASHBOARD_URL."""
    s = get_settings()
    url = (s.dashboard_url or "").strip().rstrip("/")
    return url or DEFAULT_DASHBOARD_URL


def resolved_public_landing_url() -> str:
    """Публичная витрина (:8501). Никогда не подменяет собой URL кабинета (:8502).

    Порядок: ``PUBLIC_LANDING_URL`` из env → иначе ``DEFAULT_PUBLIC_LANDING_URL``.
    """
    s = get_settings()
    configured = (s.public_landing_url or "").strip()
    if not configured:
        return DEFAULT_PUBLIC_LANDING_URL
    if configured.endswith((".html", ".htm", "/")):
        return configured
    return configured + "/"


def logout_target_is_same_app(href: str) -> bool:
    """Кабинет не хостит витрину → после logout всегда внешний переход (False).

    True только если href ошибочно указывает на тот же origin, что кабинет.
    """
    raw = (href or "").strip()
    if not raw:
        return False
    try:
        parsed = urlparse(raw)
    except Exception:
        return False
    if parsed.scheme in ("", "streamlit", "file"):
        return False
    dash = resolved_dashboard_url()
    try:
        d = urlparse(dash)
        return bool(parsed.netloc) and (parsed.netloc or "").lower() == (d.netloc or "").lower()
    except Exception:
        return False


def resolved_account_url() -> str:
    base = resolved_dashboard_url()
    return f"{base}/account" if base else ""


def resolved_privacy_email() -> str:
    """Контакт в юр. документах — тот же SUPPORT_EMAIL, если задан."""
    return resolved_support_email()


def dashboard_host_hint() -> str:
    """Хост кабинета для сравнений."""
    url = resolved_dashboard_url()
    if not url:
        return ""
    try:
        return (urlparse(url).netloc or "").lower()
    except Exception:
        return ""


def href_points_at_dashboard(href: str) -> bool:
    """True, если ссылка ведёт на тот же host, что LANDING_DASHBOARD_URL."""
    hint = dashboard_host_hint()
    if not hint or not href:
        return False
    try:
        return (urlparse(href).netloc or "").lower() == hint
    except Exception:
        return hint in href.lower()


def public_landing_port_hint() -> int:
    """Порт витрины из resolved URL (для скриптов/проб)."""
    try:
        port = urlparse(resolved_public_landing_url()).port
        return int(port) if port else 8501
    except Exception:
        return 8501
