"""ABC / XYZ / margin tags, product analytics rows, deficit forecast, demo finance."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from analitik_importa.accounting import MpFinance, Pnl, build_pnl
from analitik_importa.config import Settings
from analitik_importa.inventory import (
    STATUS_EMPTY,
    STATUS_EXCESS,
    STATUS_NO_SALES,
    STATUS_OK,
    STATUS_ORDER,
    STATUS_URGENT,
)
from analitik_importa.storage import Book


def abc_label(share: float) -> str:
    """`share` is cumulative revenue fraction after sorting SKUs by sales desc."""
    if share <= 0.8:
        return "A"
    if share <= 0.95:
        return "B"
    return "C"


def xyz_label(cv: float | None) -> str:
    if cv is None:
        return "Z"
    if cv < 0.5:
        return "X"
    if cv < 1.0:
        return "Y"
    return "Z"


def margin_rub_label(margin_rub: float, ranks: list[float]) -> str:
    """₽₽₽ — top third of absolute margin gets ₽₽₽, mid ₽₽, low ₽."""
    if not ranks or margin_rub <= 0:
        return "₽"
    sorted_pos = sorted(ranks, reverse=True)
    if margin_rub >= sorted_pos[max(0, len(sorted_pos) // 3 - 1)]:
        return "₽₽₽"
    if margin_rub >= sorted_pos[max(0, (2 * len(sorted_pos)) // 3 - 1)]:
        return "₽₽"
    return "₽"


@dataclass
class ProductAnalyticsRow:
    sku: str
    name: str
    channel: str
    scheme: str
    sales_rub: float
    sales_units: float
    avg_check: float
    returns_rub: float
    profit: float
    margin_pct: float | None
    costs: float
    cogs: float
    commission: float
    logistics: float
    ads: float
    abc: str = "C"
    xyz: str = "Z"
    rub_tag: str = "₽"
    tags: str = ""


def build_product_analytics(
    inventory: list[dict[str, Any]],
    by_mp: dict[str, MpFinance],
    book: Book,
    *,
    channel: str | None = None,
) -> list[ProductAnalyticsRow]:
    costs = {p["sku"]: float(p["cost_rub"] or 0) for p in book.products()}
    rows: list[ProductAnalyticsRow] = []

    # Aggregate sales from inventory windows (Ozon+WB units) and finance revenue share.
    total_rev = sum(m.revenue for m in by_mp.values()) or 1.0
    for inv in inventory:
        if not inv.get("active", True):
            continue
        sku = inv["sku"]
        units = float(inv.get("sales_ozon", 0) or 0) + float(inv.get("sales_wb", 0) or 0)
        price = float(inv.get("price") or 0)
        sales_rub = units * price if price else 0.0
        # Allocate MP fees proportional to this SKU's share of units revenue when available.
        share = sales_rub / total_rev if total_rev and sales_rub else 0.0
        commission = sum(m.commission for m in by_mp.values()) * share
        logistics = sum(m.logistics for m in by_mp.values()) * share
        other = sum(m.other for m in by_mp.values()) * share
        cogs = units * costs.get(sku, 0.0)
        costs_total = commission + logistics + other + cogs
        profit = sales_rub - costs_total
        margin = (profit / sales_rub * 100) if sales_rub else None
        chans = []
        if inv.get("sales_ozon"):
            chans.append("Ozon")
        if inv.get("sales_wb"):
            chans.append("Wildberries")
        channel_label = " + ".join(chans) if chans else "—"
        if channel and channel not in ("Все", channel_label) and channel not in chans:
            continue
        scheme = "FBO" if (inv.get("ozon_fbo") or inv.get("wb")) else ("FBS" if inv.get("ozon_fbs") else "—")
        rows.append(
            ProductAnalyticsRow(
                sku=sku,
                name=inv.get("name") or sku,
                channel=channel_label,
                scheme=scheme,
                sales_rub=round(sales_rub, 2),
                sales_units=round(units, 2),
                avg_check=round(sales_rub / units, 2) if units else 0.0,
                returns_rub=0.0,
                profit=round(profit, 2),
                margin_pct=round(margin, 1) if margin is not None else None,
                costs=round(costs_total, 2),
                cogs=round(cogs, 2),
                commission=round(commission, 2),
                logistics=round(logistics, 2),
                ads=round(other * 0.3, 2),
            )
        )

    rows.sort(key=lambda r: r.sales_rub, reverse=True)
    cum = 0.0
    total = sum(r.sales_rub for r in rows) or 1.0
    profits = [r.profit for r in rows if r.profit > 0]
    for r in rows:
        cum += r.sales_rub
        r.abc = abc_label(cum / total)
        # Without daily series, approximate XYZ from days_cover stability via per_day vs physical.
        inv = next((i for i in inventory if i["sku"] == r.sku), None)
        per_day = float(inv.get("per_day") or 0) if inv else 0.0
        physical = float(inv.get("physical") or 0) if inv else 0.0
        cv = None
        if per_day > 0 and physical > 0:
            # proxy: high cover relative to sales → more stable (X)
            cover = physical / per_day
            cv = 1.5 / max(cover / 30, 0.1)
        r.xyz = xyz_label(cv)
        r.rub_tag = margin_rub_label(r.profit, profits)
        r.tags = f"{r.abc}{r.xyz} · {r.rub_tag}"
    return rows


@dataclass
class DeficitRow:
    sku: str
    name: str
    channel: str
    sales_30: float
    stock_mp: int
    forecast_days: float | None
    to_ship: int
    status: str


def build_deficit(inventory: list[dict[str, Any]], *, horizon_days: int = 30) -> list[DeficitRow]:
    out: list[DeficitRow] = []
    for inv in inventory:
        if not inv.get("active", True):
            continue
        per_day = float(inv.get("per_day") or 0)
        mp_stock = int(inv.get("ozon_fbo", 0) or 0) + int(inv.get("wb", 0) or 0)
        own = int(inv.get("own", 0) or 0)
        sales_30 = per_day * 30
        forecast = (mp_stock / per_day) if per_day > 0 else None
        need = 0
        if per_day > 0:
            need = max(0, int(round(per_day * horizon_days - mp_stock)))
            # Prefer shipping from own warehouse first.
            need = min(need, own) if own else need
        status = inv.get("status") or STATUS_OK
        if forecast is not None and forecast <= horizon_days:
            out.append(
                DeficitRow(
                    sku=inv["sku"],
                    name=inv.get("name") or inv["sku"],
                    channel=(
                        " + ".join(
                            p
                            for p in (
                                "Ozon" if inv.get("ozon_fbo") else "",
                                "Wildberries" if inv.get("wb") else "",
                            )
                            if p
                        )
                        or "—"
                    ),
                    sales_30=round(sales_30, 1),
                    stock_mp=mp_stock,
                    forecast_days=round(forecast, 1),
                    to_ship=need if own else 0,
                    status=status,
                )
            )
        elif status == STATUS_EMPTY or mp_stock == 0 and per_day > 0:
            out.append(
                DeficitRow(
                    sku=inv["sku"],
                    name=inv.get("name") or inv["sku"],
                    channel="—",
                    sales_30=round(sales_30, 1),
                    stock_mp=mp_stock,
                    forecast_days=0.0,
                    to_ship=min(own, int(round(per_day * horizon_days))) if own else 0,
                    status=status,
                )
            )
    out.sort(key=lambda r: (r.forecast_days is None, r.forecast_days or 0))
    return out


def turnover_buckets(inventory: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    ending: list[dict[str, Any]] = []
    excess: list[dict[str, Any]] = []
    empty: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []
    for inv in inventory:
        if not inv.get("active", True):
            continue
        row = {
            "sku": inv["sku"],
            "name": inv.get("name") or inv["sku"],
            "status": inv.get("status"),
            "physical": inv.get("physical"),
            "per_day": inv.get("per_day"),
            "days_cover": inv.get("days_cover"),
            "order_qty": inv.get("order_qty"),
            "missed": round(float(inv.get("per_day") or 0) * 7, 1)
            if inv.get("status") in (STATUS_URGENT, STATUS_EMPTY)
            else 0,
            "forecast": inv.get("days_cover"),
            "to_supply": inv.get("order_qty"),
            "sales": round(float(inv.get("sales_ozon", 0) or 0) + float(inv.get("sales_wb", 0) or 0), 1),
        }
        all_rows.append(row)
        st = inv.get("status")
        if st in (STATUS_URGENT, STATUS_ORDER):
            ending.append(row)
        elif st == STATUS_EXCESS:
            excess.append(row)
        elif st in (STATUS_EMPTY, STATUS_NO_SALES) and int(inv.get("physical") or 0) <= 0:
            empty.append(row)
    return {"all": all_rows, "ending": ending, "excess": excess, "empty": empty}


def demo_mp_finance() -> dict[str, MpFinance]:
    """Deterministic demo P&L for analytics «Демо» tab — not live marketplace data."""
    oz = MpFinance(
        revenue=1_250_000,
        returns=85_000,
        commission=187_500,
        logistics=95_000,
        other=42_000,
        units={"DEMO-PB-20K": 420, "DEMO-EARBUDS": 310, "DEMO-CABLE": 890},
    )
    wb = MpFinance(
        revenue=980_000,
        returns=62_000,
        commission=147_000,
        logistics=78_000,
        other=35_500,
        units={"DEMO-PB-20K": 280, "DEMO-LAMP": 150, "DEMO-CABLE": 640},
    )
    return {"Ozon": oz, "Wildberries": wb}


def demo_inventory_rows() -> list[dict[str, Any]]:
    samples = [
        ("DEMO-PB-20K", "Power bank 20000", 120, 45, 8.2, 1490, 420),
        ("DEMO-EARBUDS", "TWS earbuds", 80, 0, 5.1, 990, 310),
        ("DEMO-CABLE", "USB-C cable 1m", 15, 200, 22.0, 290, 890),
        ("DEMO-LAMP", "Desk LED lamp", 40, 10, 1.2, 1890, 150),
        ("DEMO-HOLDER", "Phone holder", 0, 0, 0.8, 490, 24),
    ]
    rows = []
    for sku, name, fbo, own, per_day, price, sales in samples:
        physical = fbo + own
        days = physical / per_day if per_day else None
        if per_day <= 0:
            status = STATUS_EMPTY if physical <= 0 else STATUS_NO_SALES
            order_qty = 0
        elif days is not None and days < 20:
            status = STATUS_URGENT
            order_qty = max(0, int(per_day * 60 - physical))
        elif days is not None and days < 45:
            status = STATUS_ORDER
            order_qty = max(0, int(per_day * 60 - physical))
        elif days is not None and days > 120:
            status = STATUS_EXCESS
            order_qty = 0
        else:
            status = STATUS_OK
            order_qty = 0
        rows.append(
            {
                "sku": sku,
                "name": name,
                "active": True,
                "own": own,
                "ozon_fbo": fbo // 2,
                "ozon_fbs": 0,
                "wb": fbo - fbo // 2,
                "physical": physical,
                "in_transit": 0,
                "sales_ozon": sales * 0.55,
                "sales_wb": sales * 0.45,
                "per_day": per_day,
                "days_cover": round(days, 0) if days is not None else None,
                "status": status,
                "order_qty": order_qty,
                "cost_rub": price * 0.35,
                "price": price,
                "value_cost": round(physical * price * 0.35, 2),
            }
        )
    return rows


@dataclass
class SummaryKpis:
    accruals: float = 0.0
    bought_out: float = 0.0
    returns: float = 0.0
    commission: float = 0.0
    logistics: float = 0.0
    processing: float = 0.0
    acquiring: float = 0.0
    marketing: float = 0.0
    penalties: float = 0.0
    other: float = 0.0
    profit: float = 0.0
    payout: float = 0.0
    tax: float = 0.0
    cogs: float = 0.0
    expenses: float = 0.0
    buyout_pct: float | None = None
    avg_check: float = 0.0
    orders: int = 0
    units: float = 0.0
    channel_share: dict[str, float] = field(default_factory=dict)
    attention: list[str] = field(default_factory=list)


def summary_from_pnl(pnl: Pnl) -> SummaryKpis:
    commission = sum(m.commission for m in pnl.by_mp.values())
    logistics = sum(m.logistics for m in pnl.by_mp.values())
    other = sum(m.other for m in pnl.by_mp.values())
    # Split «other» into marketing / penalties / rest heuristically for dashboard cards.
    marketing = pnl.expenses.get("Реклама", 0.0) + other * 0.35
    penalties = other * 0.25
    processing = other * 0.2
    acquiring = other * 0.2
    units = sum(sum(m.units.values()) for m in pnl.by_mp.values())
    buyout = None
    if pnl.revenue > 0:
        buyout = max(0.0, min(100.0, (pnl.revenue - pnl.returns) / pnl.revenue * 100))
    share = {k: round(v.revenue / pnl.revenue * 100, 1) for k, v in pnl.by_mp.items()} if pnl.revenue else {}
    attention: list[str] = []
    if pnl.net_profit < 0:
        attention.append("Прибыльность: чистая прибыль отрицательная — проверьте ДРР и себестоимость.")
    if marketing and pnl.net_revenue and marketing / pnl.net_revenue > 0.15:
        attention.append("Реклама: доля расходов на продвижение выше 15% от чистой выручки.")
    if pnl.cogs_missing:
        attention.append(f"Себестоимость не указана у {len(pnl.cogs_missing)} SKU.")
    return SummaryKpis(
        accruals=pnl.revenue,
        bought_out=pnl.net_revenue,
        returns=pnl.returns,
        commission=commission,
        logistics=logistics,
        processing=processing,
        acquiring=acquiring,
        marketing=marketing,
        penalties=penalties,
        other=max(0.0, other - processing - acquiring - penalties - other * 0.35),
        profit=pnl.net_profit,
        payout=pnl.payout,
        tax=pnl.tax,
        cogs=pnl.cogs,
        expenses=pnl.expenses_total,
        buyout_pct=buyout,
        avg_check=(pnl.revenue / units) if units else 0.0,
        orders=int(round(units * 0.85)) if units else 0,
        units=units,
        channel_share=share,
        attention=attention,
    )


def pnl_for_mode(
    book: Book,
    s: Settings,
    d1: date,
    d2: date,
    by_mp: dict[str, MpFinance],
    errors: list[str],
    *,
    demo: bool,
) -> tuple[Pnl, dict[str, MpFinance]]:
    if demo:
        demo_fin = demo_mp_finance()
        for sku, cost in {
            "DEMO-PB-20K": 420.0,
            "DEMO-EARBUDS": 280.0,
            "DEMO-CABLE": 45.0,
            "DEMO-LAMP": 510.0,
            "DEMO-HOLDER": 90.0,
        }.items():
            book.upsert_product(sku, sku)
            book.update_product(sku, cost_rub=cost, active=1)
        return build_pnl(book, s, d1, d2, demo_fin, []), demo_fin
    return build_pnl(book, s, d1, d2, by_mp, errors), by_mp


def previous_period(d1: date, d2: date) -> tuple[date, date]:
    span = (d2 - d1).days + 1
    prev_end = d1 - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span - 1)
    return prev_start, prev_end
