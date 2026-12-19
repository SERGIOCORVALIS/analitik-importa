"""Лендинг, демо, биллинг-заглушка, каркас Сбер OAuth."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.accounts import PLANS, PAID_PLAN_IDS, register_user
from analitik_importa.billing import (
    activate_plan_fields,
    luhn_ok,
    new_order_id,
    plan_amount_rub,
    qr_svg,
    sbp_payload,
    settle_payment_stub,
    validate_card,
)
from analitik_importa.demo_data import DEMO_BANNER, demo_ads_bundle, demo_inventory_rows, demo_kpi
from analitik_importa.privacy import active_consents
from analitik_importa.sber_auth import (
    SberOAuthConfig,
    build_sber_biz_authorize_url,
    build_sber_id_authorize_url,
    exchange_code_stub,
    map_sber_profile_to_user_fields,
    new_oidc_nonce,
    new_oidc_state,
)
from analitik_importa.storage import Book
from analitik_importa.landing_content import LANDING_BENEFITS, LANDING_BRAND, LANDING_HEADLINE, LANDING_LEAD


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def test_landing_copy_complete() -> None:
    assert "импорта" in LANDING_BRAND.lower() or "analitik" in LANDING_BRAND.lower()
    assert LANDING_HEADLINE
    assert "Кита" in LANDING_LEAD or "Китае" in LANDING_LEAD
    assert len(LANDING_BENEFITS) >= 4
    titles = " ".join(t for t, _ in LANDING_BENEFITS).lower()
    assert "склад" in titles
    assert "канал" in titles or "реклам" in titles


def test_demo_data_marked_and_banner() -> None:
    assert "Демо" in DEMO_BANNER
    inv = demo_inventory_rows()
    assert inv and all(r.get("is_demo") for r in inv)
    assert demo_kpi()["is_demo"] is True
    ads = demo_ads_bundle(days=7)
    assert len(ads) >= 5
    assert all(s.is_demo for s in ads)


def test_plans_and_trial_amount() -> None:
    assert "trial" in PLANS and PLANS["trial"]["price_rub"] == 0
    assert set(PAID_PLAN_IDS) <= set(PLANS)
    assert plan_amount_rub("starter") == PLANS["starter"]["price_rub"]


def test_card_validation_and_stub_settle(tmp_path: Path) -> None:
    # Visa test Luhn: 4111111111111111
    assert luhn_ok("4111111111111111")
    bad = validate_card("1234", "01/20", "12")
    assert bad.ok is False
    good = validate_card("4111111111111111", "12/30", "123")
    assert good.ok and good.last4 == "1111"

    order = new_order_id()
    pay = {
        "public_id": order,
        "user_id": None,
        "plan_id": "starter",
        "amount_rub": plan_amount_rub("starter"),
        "method": "card",
        "status": "pending",
        "expires_at": activate_plan_fields("starter")["plan_expires_at"],
        "meta": {},
    }
    result = settle_payment_stub(pay, card=good)
    assert result.payment["status"] == "paid"
    assert result.activated and result.activated["plan_id"] == "starter"


def test_sbp_qr_stub_requires_force(tmp_path: Path) -> None:
    order = new_order_id()
    payload = sbp_payload(order_id=order, amount_rub=1990)
    assert order in payload and "Sum=" in payload
    svg = qr_svg(payload)
    assert "<svg" in svg.lower()
    pay = {
        "public_id": order,
        "plan_id": "pro",
        "method": "sbp_qr",
        "status": "pending",
        "expires_at": activate_plan_fields("pro")["plan_expires_at"],
        "meta": {},
        "payload": payload,
    }
    pending = settle_payment_stub(pay, force=False)
    assert pending.payment["status"] == "pending"
    paid = settle_payment_stub(pay, force=True)
    assert paid.payment["status"] == "paid"
    assert paid.activated["plan_id"] == "pro"


def test_payment_persisted_and_activates_user(tmp_path: Path) -> None:
    b = Book(path=tmp_path / "pay.db")
    user = register_user(
        b,
        email="pay@example.com",
        password="secret1234",
        accepted_consents=_consents(),
        ip_address="127.0.0.1",
    )
    now_fields = activate_plan_fields("business")
    public_id = new_order_id()
    from analitik_importa.accounts import _iso, _now
    from analitik_importa.billing import payment_expires_at

    now = _now()
    b.create_payment_row(
        {
            "public_id": public_id,
            "user_id": int(user["id"]),
            "plan_id": "business",
            "amount_rub": plan_amount_rub("business"),
            "method": "sbp_qr",
            "status": "pending",
            "payload": sbp_payload(order_id=public_id, amount_rub=plan_amount_rub("business")),
            "meta": {},
            "created_at": _iso(now),
            "updated_at": _iso(now),
            "expires_at": _iso(payment_expires_at("sbp_qr", now=now)),
            "paid_at": None,
        }
    )
    pay = b.get_payment_by_public_id(public_id)
    assert pay and pay["status"] == "pending"
    result = settle_payment_stub(pay, force=True)
    b.update_payment_row(public_id, status="paid", paid_at=result.payment["paid_at"], meta=result.payment.get("meta"))
    b.update_user_plan(int(user["id"]), now_fields["plan_id"], now_fields["plan_expires_at"])
    refreshed = b.get_user(int(user["id"]))
    assert refreshed["plan_id"] == "business"


def test_sber_scaffold_urls_and_mapping() -> None:
    cfg = SberOAuthConfig(
        sber_id_client_id="id-client",
        sber_id_redirect_uri="https://app.example/cb/sber-id",
        sber_biz_client_id="biz-client",
        sber_biz_redirect_uri="https://app.example/cb/sber-biz",
    )
    assert cfg.sber_id_ready() and cfg.sber_biz_ready()
    state, nonce = new_oidc_state(), new_oidc_nonce()
    id_url = build_sber_id_authorize_url(cfg, state=state, nonce=nonce)
    assert "id.sber.ru" in id_url and "client_id=id-client" in id_url
    biz_url = build_sber_biz_authorize_url(cfg, state=state, nonce=nonce)
    assert "sbi.sberbank.ru" in biz_url and "openid" in biz_url
    mapped = map_sber_profile_to_user_fields(
        {"sub": "abc-123", "email": "Boss@Mail.RU", "name": "Иван", "inn": "7707083893"},
        provider="sber_biz",
    )
    assert mapped["email"] == "boss@mail.ru"
    assert mapped["provider_sub"] == "abc-123"
    with pytest.raises(NotImplementedError):
        exchange_code_stub(provider="sber_id", code="deadbeef-code")


def test_sber_not_ready_without_env() -> None:
    cfg = SberOAuthConfig()
    assert not cfg.sber_id_ready()
    with pytest.raises(RuntimeError):
        build_sber_id_authorize_url(cfg, state="x", nonce="y")


def test_users_sessions_indexes_exist(tmp_path: Path) -> None:
    b = Book(path=tmp_path / "idx.db")
    with b._conn() as c:
        idx = {r[1] for r in c.execute("PRAGMA index_list('users')").fetchall()}
        assert "ux_users_email" in idx
        idx_s = {r[1] for r in c.execute("PRAGMA index_list('sessions')").fetchall()}
        assert "ux_sessions_token_hash" in idx_s
        idx_p = {r[1] for r in c.execute("PRAGMA index_list('payments')").fetchall()}
        assert "ux_payments_public_id" in idx_p
