"""Настройки кабинета арендатора без Streamlit: seller-ключи и SQL-предпочтения."""

from __future__ import annotations

from analitik_importa.config import Settings, get_settings
from analitik_importa.shop_credentials import settings_for_cabinet
from analitik_importa.storage import Book
from analitik_importa.tenant import LEGACY_TENANT_ID
from analitik_importa.tenant_prefs import overlay_tenant_prefs


def settings_for_tenant(
    book: Book,
    tenant_id: int | None = None,
    *,
    base: Settings | None = None,
) -> Settings:
    """Settings кабинета: срезать чужие seller-ключи и наложить tenant_settings."""
    tid = book.tenant_id if tenant_id is None else int(tenant_id)
    scoped_book = book if book.tenant_id == tid else book.for_user(tid)
    raw = base or get_settings()
    stripped = settings_for_cabinet(raw, tid)
    if tid == LEGACY_TENANT_ID:
        return stripped
    return overlay_tenant_prefs(stripped, scoped_book.tenant_settings_map())
