"""Истёкший trial закрывает кабинет, но оставляет оплату, вход и выгрузку."""

from __future__ import annotations

import inspect
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from analitik_importa.accounts import PAYWALL_ALLOWED_PATHS, register_user, subscription_active
from analitik_importa.jobs import sync_tenant_batch
from analitik_importa.landing_api import login_from_landing, register_from_landing
from analitik_importa.privacy import active_consents
from analitik_importa.redis_store import reset_redis_for_tests
from analitik_importa.storage import Book
from analitik_importa.sync_service import SyncResult
from analitik_importa.ui import account as acc
from analitik_importa.ui import billing_page as billing_mod
from analitik_importa.ui import help_page as help_mod

ROOT = Path(__file__).resolve().parents[1]


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def _expire_plan(book: Book, user_id: int, plan_id: str = "trial") -> None:
    past = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    book.update_user_plan(int(user_id), plan_id, past, is_active=1)


def test_subscription_active_false_after_expiry(tmp_path: Path) -> None:
    book = Book(tmp_path / "trial.sqlite3")
    user = register_user(book, email="trial@example.com", password="secret1234", accepted_consents=_consents())
    assert subscription_active(user) is True
    _expire_plan(book, int(user["id"]))
    expired = book.get_user(int(user["id"]))
    assert expired is not None
    assert subscription_active(expired) is False


def test_expired_plan_cannot_add_shop(tmp_path: Path) -> None:
    book = Book(tmp_path / "shop-expired.sqlite3")
    user = register_user(book, email="shop-exp@example.com", password="secret1234", accepted_consents=_consents())
    uid = int(user["id"])
    _expire_plan(book, uid)
    with pytest.raises(ValueError, match="Подписка истекла"):
        book.for_user(uid).add_shop("Ozon", "ozon", credentials={"ozon_api_key": "k"}, user_id=uid)


def test_expired_tenant_skipped_by_jobs_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "")
    from analitik_importa.config import get_settings

    get_settings.cache_clear()
    reset_redis_for_tests()
    book = Book(tmp_path / "jobs-expired.sqlite3")
    live = register_user(book, email="live-sync@example.com", password="secret1234", accepted_consents=_consents())
    dead = register_user(book, email="dead-sync@example.com", password="secret1234", accepted_consents=_consents())
    live_id, dead_id = int(live["id"]), int(dead["id"])
    book.for_user(live_id).add_shop("Live", "ozon", credentials={"ozon_api_key": "a"}, user_id=live_id)
    book.for_user(dead_id).add_shop("Dead", "wb", credentials={"wb_api_token": "b"}, user_id=dead_id)
    _expire_plan(book, dead_id)

    seen: list[int] = []

    def fake_sync(scoped: Book, settings, *, pull_orders: bool = True) -> SyncResult:
        seen.append(scoped.tenant_id)
        return SyncResult(run_id=1, status="ok", detail="mock")

    monkeypatch.setattr("analitik_importa.jobs.run_sync", fake_sync)
    result = sync_tenant_batch(book, batch=10)
    assert result["sync_attempted"] == 1
    assert seen == [live_id]


def test_login_allows_expired_plan_and_rejects_disabled(tmp_path: Path) -> None:
    book = Book(tmp_path / "login-expired.sqlite3")
    created = register_from_landing(
        book,
        email="login-exp@example.com",
        password="secret1234",
        password2="secret1234",
        consents=_consents(),
    )
    uid = int(created["user_id"])
    _expire_plan(book, uid)
    login = login_from_landing(book, email="login-exp@example.com", password="secret1234")
    assert login["ok"] is True
    future = (datetime.now() + timedelta(days=10)).isoformat(timespec="seconds")
    book.update_user_plan(uid, "trial", future, is_active=0)
    with pytest.raises(ValueError, match="Аккаунт отключён"):
        login_from_landing(book, email="login-exp@example.com", password="secret1234")


def test_dashboard_and_help_billing_paywall_contract() -> None:
    dash = (ROOT / "src" / "analitik_importa" / "dashboard.py").read_text(encoding="utf-8")
    assert "PAYWALL_ALLOWED_PATHS" in dash
    assert "_stop_for_expired_plan" in dash
    assert "require_plan=False" in inspect.getsource(billing_mod.page_billing)
    assert "require_plan=False" in inspect.getsource(help_mod.page_help)
    assert PAYWALL_ALLOWED_PATHS == frozenset({"account", "billing", "help", "privacy", "agreement"})
    assert "stop_for_expired_plan" in inspect.getsource(acc.require_cabinet_access)
