"""Биллинг и оплата подписки.

Масштаб ~1.5M: платежи создаются как ``pending`` без блокировок; активация тарифа —
точечный UPDATE по ``public_id`` / PRIMARY KEY. Полный PAN не храним.
Живой эквайер — ЮKassa при ключах; stub только вне prod и не выдаёт себя за оплату.
"""

from __future__ import annotations

import hashlib
import io
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from analitik_importa.accounts import PLANS, PAID_PLAN_IDS, _iso, _now, parse_iso

PaymentMethod = Literal["sbp_qr", "card"]
PaymentStatus = Literal["pending", "paid", "expired", "failed", "cancelled"]

SBP_QR_TTL_SEC = 15 * 60  # 15 минут на оплату по QR
CARD_STUB_SETTLE_MS = 0  # мгновенная заглушка (без sleep в проде)


@dataclass(frozen=True)
class CardValidation:
    ok: bool
    errors: tuple[str, ...]
    last4: str = ""
    brand: str = ""


def luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False
    s = 0
    parity = len(digits) % 2
    for i, d in enumerate(digits):
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        s += d
    return s % 10 == 0


def validate_card(number: str, expiry: str, cvv: str) -> CardValidation:
    """Валидация формы карты. Данные в банк не отправляются."""
    errors: list[str] = []
    digits = re.sub(r"\D", "", number or "")
    if not luhn_ok(digits):
        errors.append("Некорректный номер карты")
    exp = (expiry or "").strip().replace(" ", "")
    m = re.fullmatch(r"(\d{2})[/.](\d{2})", exp)
    if not m:
        errors.append("Срок: ММ/ГГ")
    else:
        mm, yy = int(m.group(1)), int(m.group(2))
        if mm < 1 or mm > 12:
            errors.append("Месяц срока неверный")
        else:
            # карта действует до конца месяца
            year = 2000 + yy
            now = _now()
            if year < now.year or (year == now.year and mm < now.month):
                errors.append("Срок карты истёк")
    cvv_digits = re.sub(r"\D", "", cvv or "")
    if len(cvv_digits) not in (3, 4):
        errors.append("CVV: 3 или 4 цифры")
    brand = "mir" if digits.startswith("2") else "visa" if digits.startswith("4") else "mc" if digits.startswith(("5", "2")) else "card"
    if digits.startswith("2"):
        brand = "mir"
    elif digits.startswith("4"):
        brand = "visa"
    elif digits.startswith(("51", "52", "53", "54", "55", "22", "23", "24", "25", "26", "27")):
        brand = "mc"
    return CardValidation(ok=not errors, errors=tuple(errors), last4=digits[-4:] if len(digits) >= 4 else "", brand=brand)


def new_order_id() -> str:
    """Публичный номер заказа (уникальный, без скана таблицы)."""
    ts = datetime.now().strftime("%y%m%d")
    return f"AI-{ts}-{secrets.token_hex(4).upper()}"


def plan_amount_rub(plan_id: str) -> float:
    plan = PLANS.get(plan_id)
    if not plan:
        raise ValueError(f"Неизвестный тариф: {plan_id}")
    if plan_id == "trial":
        return 0.0
    return float(plan["price_rub"])


def sbp_payload(*, order_id: str, amount_rub: float, merchant_name: str = "Analitik Importa") -> str:
    """Строка для QR (ST00012-подобный stub, не живой СБП-мерчант)."""
    # Формат демонстрационный: реальный СБП payload выдаёт банк при подключении мерчанта.
    kopecks = int(round(amount_rub * 100))
    return (
        f"ST00012|Name={merchant_name}|Purpose=Подписка {order_id}|"
        f"Sum={kopecks}|Order={order_id}|Stub=1"
    )


def qr_svg(data: str, *, box: int = 6) -> str:
    """SVG QR. Предпочтительно qrcode; иначе — детерминированная матрица-заглушка."""
    try:
        import qrcode
        from qrcode.image.svg import SvgPathImage

        qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=box, border=2)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(image_factory=SvgPathImage)
        buf = io.BytesIO()
        img.save(buf)
        return buf.getvalue().decode("utf-8")
    except Exception:
        return _fallback_qr_svg(data, size=box * 29)


def _fallback_qr_svg(data: str, *, size: int = 180) -> str:
    """Визуальная матрица из хэша (для UI без зависимости qrcode). Не для сканирования банком."""
    digest = hashlib.sha256(data.encode("utf-8")).digest()
    n = 21
    cells = []
    for y in range(n):
        for x in range(n):
            bit = digest[(y * n + x) % len(digest)]
            # finder-ish corners
            finder = (x < 3 and y < 3) or (x >= n - 3 and y < 3) or (x < 3 and y >= n - 3)
            on = finder or (bit & 1)
            if on:
                cells.append(f'<rect x="{x}" y="{y}" width="1" height="1"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{size}" height="{size}">'
        f'<rect width="{n}" height="{n}" fill="#fff"/>'
        f'<g fill="#111">{"".join(cells)}</g></svg>'
    )


def payment_expires_at(method: PaymentMethod, *, now: datetime | None = None) -> datetime:
    base = now or _now()
    if method == "sbp_qr":
        return base + timedelta(seconds=SBP_QR_TTL_SEC)
    return base + timedelta(minutes=30)


def activate_plan_fields(plan_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Поля для UPDATE users / session после успешной оплаты."""
    plan = PLANS.get(plan_id)
    if not plan:
        raise ValueError(f"Неизвестный тариф: {plan_id}")
    if plan_id not in PAID_PLAN_IDS and plan_id != "trial":
        raise ValueError(f"Тариф нельзя активировать оплатой: {plan_id}")
    days = int(plan.get("days") or 30)
    start = now or _now()
    return {
        "plan_id": plan_id,
        "plan_expires_at": _iso(start + timedelta(days=days)),
        "is_active": 1,
    }


@dataclass
class PaymentResult:
    payment: dict[str, Any]
    activated: dict[str, Any] | None = None


def billing_stub_allowed() -> bool:
    """Демо-settle только вне prod, либо при явном ALLOW_BILLING_STUB=true."""
    import os

    flag = (os.environ.get("ALLOW_BILLING_STUB") or "").strip().lower()
    if flag in {"1", "true", "yes"}:
        return True
    if flag in {"0", "false", "no"}:
        return False
    from analitik_importa.http_security import is_production

    return not is_production()


def settle_payment_stub(
    payment: dict[str, Any],
    *,
    card: CardValidation | None = None,
    force: bool = False,
    now: datetime | None = None,
) -> PaymentResult:
    """Асинхронная модель: взять pending → paid без блокировок соседних платежей.

    ``force`` — симуляция успешной СБП-оплаты (кнопка «оплачено» / автотест).
    Карта — только после ``validate_card``.ok.
    """
    if not billing_stub_allowed():
        raise RuntimeError("Демо-оплата выключена: живой эквайер ещё не подключён.")
    now = now or _now()
    status = payment.get("status") or "pending"
    if status == "paid":
        return PaymentResult(payment=payment, activated=None)
    if status in ("cancelled", "failed"):
        raise ValueError(f"Платёж в статусе {status}")
    exp = parse_iso(payment.get("expires_at"))
    if exp and exp < now and not force:
        updated = {**payment, "status": "expired", "updated_at": _iso(now)}
        return PaymentResult(payment=updated, activated=None)

    method = payment.get("method")
    if method == "card":
        if card is None or not card.ok:
            raise ValueError("Карта не прошла валидацию")
        meta = {"last4": card.last4, "brand": card.brand, "stub": True}
    elif method == "sbp_qr":
        if not force:
            # Ожидание асинхронного webhook'а эквайера (здесь — только stub force/simulate).
            return PaymentResult(payment=payment, activated=None)
        meta = {"stub": True, "channel": "sbp"}
    else:
        raise ValueError(f"Неизвестный способ: {method}")

    # Имитация неблокирующего settle (без time.sleep в горячем пути).
    if CARD_STUB_SETTLE_MS:
        time.sleep(CARD_STUB_SETTLE_MS / 1000.0)

    plan_id = str(payment["plan_id"])
    activated = activate_plan_fields(plan_id, now=now)
    updated = {
        **payment,
        "status": "paid",
        "paid_at": _iso(now),
        "updated_at": _iso(now),
        "meta": {**(payment.get("meta") or {}), **meta},
    }
    return PaymentResult(payment=updated, activated=activated)


def seconds_left(expires_at: str | None, *, now: datetime | None = None) -> int:
    exp = parse_iso(expires_at)
    if not exp:
        return 0
    return max(0, int((exp - (now or _now())).total_seconds()))
