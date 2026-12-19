"""Выход и гости всегда уходят на витрину :8501; кабинет — :8502 без лендинга."""

from __future__ import annotations

import inspect

import pytest

from analitik_importa.config import get_settings
from analitik_importa.site_urls import (
    DEFAULT_DASHBOARD_URL,
    DEFAULT_PUBLIC_LANDING_URL,
    logout_target_is_same_app,
    resolved_dashboard_url,
    resolved_public_landing_url,
)


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_defaults_vitrine_8501_cabinet_8502(monkeypatch: pytest.MonkeyPatch) -> None:
    # Пустая строка перекрывает .env: иначе локальный PUBLIC_LANDING_URL
    # с боевым доменом маскирует дефолт :8501.
    monkeypatch.setenv("PUBLIC_LANDING_URL", "")
    monkeypatch.setenv("LANDING_DASHBOARD_URL", "")
    monkeypatch.setenv("DASHBOARD_URL", "")
    get_settings.cache_clear()
    landing = resolved_public_landing_url()
    dash = resolved_dashboard_url()
    assert "8501" in landing
    assert landing == DEFAULT_PUBLIC_LANDING_URL
    assert dash.endswith("8502")
    assert dash == DEFAULT_DASHBOARD_URL
    # Витрина и кабинет — разные origin → logout не same-app
    assert logout_target_is_same_app(landing) is False


def test_explicit_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PUBLIC_LANDING_URL", "http://127.0.0.1:8501/")
    monkeypatch.setenv("LANDING_DASHBOARD_URL", "http://127.0.0.1:8502")
    get_settings.cache_clear()
    assert "8501" in resolved_public_landing_url()
    assert resolved_dashboard_url().endswith("8502")
    assert logout_target_is_same_app(resolved_public_landing_url()) is False


def test_logout_never_treats_vitrine_as_cabinet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PUBLIC_LANDING_URL", "http://127.0.0.1:8501/")
    monkeypatch.setenv("LANDING_DASHBOARD_URL", "http://127.0.0.1:8502")
    get_settings.cache_clear()
    assert logout_target_is_same_app("http://127.0.0.1:8501/") is False
    # Ошибочный same-host: витрина = кабинет
    assert logout_target_is_same_app("http://127.0.0.1:8502/") is True


def test_account_logout_helpers_importable() -> None:
    from analitik_importa.ui import account as acc

    assert callable(acc.logout_to_landing)
    assert callable(acc._public_landing_href)
    assert callable(acc._clear_auth_session)
    src = inspect.getsource(acc.logout_to_landing)
    assert "location.replace" in src
    assert "switch_page" not in src


def test_streamlit_landing_is_redirect_only() -> None:
    from analitik_importa.ui import landing as L

    src = inspect.getsource(L)
    assert "redirect_guest_to_vitrine" in src
    assert "LANDING_HOWTO" not in src
    assert "Как это работает" not in src
    home_src = inspect.getsource(
        __import__("analitik_importa.ui.home", fromlist=["page_home"]).page_home
    )
    assert "require_cabinet_access" in home_src
