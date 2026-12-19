"""Текстовые квитанции по платежам (скачивание из кабинета)."""

from __future__ import annotations

from typing import Any

from analitik_importa.accounts import PLANS


def receipt_text(pay: dict[str, Any], *, email: str = "") -> str:
    plan_id = str(pay.get("plan_id") or "")
    plan_name = (PLANS.get(plan_id) or {}).get("name") or plan_id
    method = str(pay.get("method") or "")
    method_ru = "QR СБП" if method == "sbp_qr" else "Банковская карта" if method == "card" else method
    status = str(pay.get("status") or "")
    lines = [
        "Квитанция Analitik Importa",
        "=" * 40,
        f"Номер заказа: {pay.get('public_id') or '—'}",
        f"Email: {email or '—'}",
        f"Тариф: {plan_name} ({plan_id})",
        f"Сумма: {float(pay.get('amount_rub') or 0):.2f} ₽",
        f"Способ: {method_ru}",
        f"Статус: {status}",
        f"Создан: {pay.get('created_at') or '—'}",
        f"Оплачен: {pay.get('paid_at') or '—'}",
        "=" * 40,
        "Документ сформирован в кабинете. Живой эквайер может быть не подключён.",
    ]
    return "\n".join(lines) + "\n"


def receipt_filename(pay: dict[str, Any]) -> str:
    pid = str(pay.get("public_id") or "payment").replace("/", "-")
    return f"receipt_{pid}.txt"
