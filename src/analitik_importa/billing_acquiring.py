"""Живой эквайринг ЮKassa: создание платежа и webhook с повторной проверкой API.

Без YOOKASSA_SHOP_ID / YOOKASSA_SECRET_KEY модуль не создаёт оплату и не помечает paid.
Webhook не доверяет телу: статус читается из API ЮKassa. Повтор paid — идемпотентен.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from analitik_importa.accounts import _iso, _now
from analitik_importa.billing import PaymentResult, activate_plan_fields

YOOKASSA_API = "https://api.yookassa.ru/v3"


def acquiring_configured() -> bool:
    return bool(_shop_id() and _secret())


def _shop_id() -> str:
    return (os.environ.get("YOOKASSA_SHOP_ID") or "").strip()


def _secret() -> str:
    return (os.environ.get("YOOKASSA_SECRET_KEY") or "").strip()


def _return_url() -> str:
    return (
        os.environ.get("YOOKASSA_RETURN_URL")
        or os.environ.get("LANDING_DASHBOARD_URL")
        or "http://127.0.0.1:8502"
    ).rstrip("/") + "/billing"


def create_acquiring_payment(
    *,
    public_id: str,
    amount_rub: float,
    description: str,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    if not acquiring_configured():
        raise RuntimeError("Эквайер не настроен: задайте YOOKASSA_SHOP_ID и YOOKASSA_SECRET_KEY.")
    payload = {
        "amount": {"value": f"{float(amount_rub):.2f}", "currency": "RUB"},
        "capture": True,
        "confirmation": {"type": "redirect", "return_url": _return_url()},
        "description": description[:128],
        "metadata": {"public_id": public_id},
    }
    own = client is None
    http = client or httpx.Client(timeout=20.0)
    try:
        response = http.post(
            f"{YOOKASSA_API}/payments",
            json=payload,
            auth=(_shop_id(), _secret()),
            headers={"Idempotence-Key": public_id, "Content-Type": "application/json"},
        )
        response.raise_for_status()
        data = response.json()
    finally:
        if own:
            http.close()
    confirmation = data.get("confirmation") or {}
    return {
        "provider": "yookassa",
        "provider_payment_id": str(data.get("id") or ""),
        "status": str(data.get("status") or ""),
        "confirmation_url": str(confirmation.get("confirmation_url") or ""),
        "raw_status": data.get("status"),
    }


def fetch_acquiring_payment(provider_payment_id: str, *, client: httpx.Client | None = None) -> dict[str, Any]:
    if not acquiring_configured():
        raise RuntimeError("Эквайер не настроен: задайте YOOKASSA_SHOP_ID и YOOKASSA_SECRET_KEY.")
    pid = (provider_payment_id or "").strip()
    if not pid:
        raise ValueError("Пустой идентификатор платежа эквайера.")
    own = client is None
    http = client or httpx.Client(timeout=20.0)
    try:
        response = http.get(f"{YOOKASSA_API}/payments/{pid}", auth=(_shop_id(), _secret()))
        response.raise_for_status()
        return dict(response.json())
    finally:
        if own:
            http.close()


def apply_verified_webhook(
    payment_row: dict[str, Any],
    provider_payload: dict[str, Any],
) -> PaymentResult:
    """Активировать тариф только если API эквайера подтвердил succeeded и сумму."""
    status = str(provider_payload.get("status") or "")
    meta_id = str((provider_payload.get("metadata") or {}).get("public_id") or "")
    public_id = str(payment_row.get("public_id") or "")
    if meta_id and meta_id != public_id:
        raise ValueError("Webhook не совпадает с локальным платежом.")
    amount = (provider_payload.get("amount") or {}).get("value")
    if amount is not None and abs(float(amount) - float(payment_row["amount_rub"])) > 0.009:
        raise ValueError("Сумма webhook не совпадает с платежом.")
    if payment_row.get("status") == "paid":
        return PaymentResult(payment=payment_row, activated=None)
    now = _now()
    if status == "canceled":
        updated = {**payment_row, "status": "cancelled", "updated_at": _iso(now)}
        return PaymentResult(payment=updated, activated=None)
    if status != "succeeded":
        return PaymentResult(payment=payment_row, activated=None)
    activated = activate_plan_fields(str(payment_row["plan_id"]), now=now)
    updated = {
        **payment_row,
        "status": "paid",
        "paid_at": _iso(now),
        "updated_at": _iso(now),
        "meta": {
            **(payment_row.get("meta") or {}),
            "provider": "yookassa",
            "provider_payment_id": str(provider_payload.get("id") or ""),
            "stub": False,
        },
    }
    return PaymentResult(payment=updated, activated=activated)
