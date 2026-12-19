from __future__ import annotations

import html
from datetime import date, datetime

import pandas as pd 
import streamlit as st

from analitik_importa.accounting import build_pnl
from analitik_importa.inventory import STATUS_EMPTY, STATUS_ORDER, STATUS_URGENT
from analitik_importa.report import VERDICT_COLOR, VERDICT_RU
from analitik_importa.trend_scan import latest_scan
from analitik_importa.ui import nav
from analitik_importa.ui.common import (
    Kpi,
    badge,
    book,
    connections_note,
    fmt_num,
    fmt_rub,
    kpi_row,
    page_hero,
    refresh_button,
    settings,
    snapshot,
)
from analitik_importa.ui.finance import load_mp_finance
from analitik_importa.ui.stock import inventory_df

HOME_CHANNEL_ORDER = (
    "mega",
    "wb",
    "ozon",
    "ym",
    "aliexpress",
    "avito",
    "vk",
    "ebay",
    "amazon",
    "site",
)

_STATE_COLOR = {
    "live": "#10b981",
    "keys_only": "#f59e0b",
    "niche_only": "#6366f1",
    "not_implemented": "#94a3b8",
    "disconnected": "#94a3b8",
    "error": "#dc2626",
}
_STATE_LABEL = {
    "live": "Подключён",
    "keys_only": "Только ключи",
    "niche_only": "Только ниша",
    "not_implemented": "Скоро",
    "disconnected": "Не подключён",
    "error": "Ошибка",
}


def _channel_rows() -> list[dict]:
    from analitik_importa.sync_service import (
        CHANNEL_LABELS,
        build_channel_status_map,
        merge_channel_status_rows,
    )

    b = book()
    s = settings()
    stored = {r["channel"]: r for r in b.channel_statuses()}
    built = build_channel_status_map(s, b, None)
    rows = merge_channel_status_rows(stored, built, HOME_CHANNEL_ORDER)
    for row in rows:
        row["label"] = CHANNEL_LABELS.get(row["channel"], row["channel"])
    return rows


def _connected_shop_count() -> tuple[int, int]:
    from analitik_importa.sync_service import count_live_channels

    rows = _channel_rows()
    liveish = count_live_channels(rows)
    uid = None
    try:
        from analitik_importa.ui.account import current_user_id, is_demo_mode

        if not is_demo_mode():
            uid = current_user_id()
    except Exception:
        uid = None
    registered = len(book().shops(active_only=True, user_id=uid))
    return liveish, registered


def _goto(page_key: str) -> None:
    st.switch_page(nav.page(page_key))


def _click_block(*, emoji: str, title: str, text: str, page_key: str, btn_key: str) -> None:
    """Кликабельный блок главной: карточка + переход на страницу."""
    with st.container(border=True):
        st.markdown(f"### {emoji} {title}")
        st.caption(text)
        c1, c2 = st.columns([3, 1])
        with c1:
            st.page_link(nav.page(page_key), label=f"Открыть «{title}»", icon=":material/arrow_forward:")
        with c2:
            if st.button("Перейти", key=btn_key, width="stretch"):
                _goto(page_key)


def _render_channel_status_panel() -> None:
    rows = _channel_rows()
    liveish, registered = _connected_shop_count()
    with st.container(border=True):
        st.markdown("#### Каналы продаж")
        st.caption(
            f"Живые каналы: **{liveish}** из {len(rows)} · магазинов в реестре: **{registered}**. "
            "«Только ключи» в подключённые не входят."
        )
        cards = []
        for row in rows:
            state = row.get("state") or "disconnected"
            color = _STATE_COLOR.get(state, "#94a3b8")
            detail = row.get("shop_names") or row.get("detail") or ""
            cards.append(
                f'<div class="home-ch-card">'
                f'<div class="ch-name">{html.escape(row.get("label") or row["channel"])}</div>'
                f'<div class="ch-state" style="color:{color}">'
                f'<span class="ch-dot" style="background:{color}"></span>'
                f'{html.escape(_STATE_LABEL.get(state, state))}</div>'
                f'<div class="ch-detail">{html.escape(str(detail)[:80])}</div>'
                f"</div>"
            )
        st.markdown(f'<div class="home-ch-grid">{"".join(cards)}</div>', unsafe_allow_html=True)
        b1, b2 = st.columns(2)
        with b1:
            st.page_link(nav.page("channels"), label="Каналы и подключение", icon=":material/add_link:")
        with b2:
            st.page_link(nav.page("inventory"), label="Склад и остатки", icon=":material/warehouse:")


def _render_alerts_panel() -> None:
    alerts = book().recent_alerts(6, unacked_only=True)
    if not alerts:
        return
    colors = {"high": "#dc2626", "mid": "#f59e0b", "info": "#4f46e5"}
    with st.container(border=True):
        st.markdown("#### Алерты")
        for a in alerts:
            st.markdown(
                f'{badge(a.get("level") or "mid", colors.get(a.get("level") or "mid", "#94a3b8"))} '
                f'{html.escape(a.get("message") or "")}',
                unsafe_allow_html=True,
            )
            if st.button("Прочитано", key=f"ack_alert_{a['id']}"):
                book().ack_alert(int(a["id"]))
                st.rerun()


def todo(level: str, text: str, page_key: str, button: str) -> None:
    colors = {"high": "#dc2626", "mid": "#f59e0b", "info": "#4f46e5", "ok": "#10b981"}
    labels = {"high": "срочно", "mid": "важно", "info": "к сведению", "ok": "всё хорошо"}
    c1, c2 = st.columns([5, 1])
    c1.markdown(f'{badge(labels[level], colors[level])} {html.escape(text)}', unsafe_allow_html=True)
    if c2.button(button, key=f"todo_{page_key}_{text[:20]}", width="stretch"):
        _goto(page_key)


def _render_onboarding() -> None:
    with st.container(border=True):
        st.markdown("#### Первые шаги")
        st.markdown(
            "1. Добавьте магазин **Ozon**, **Wildberries**, **Яндекс Маркет**, **Авито** или свой сайт.\n"
            "2. Сохраните Seller API ключи в карточке магазина.\n"
            "3. Запустите синхронизацию — цифры продаж появятся только из API.\n"
            "4. Посчитайте юнит-экономику до закупки.\n"
            "5. Поиск товаров смотрит публичные страницы — это не продажи маркетплейсов РФ."
        )
        st.caption(
            "Мегамаркет пока только сохраняет ключи. AliExpress и VK как кабинеты продавца ещё не подключены."
        )
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.page_link(nav.page("channels"), label="Подключить канал", icon=":material/add_link:")
        with c2:
            st.page_link(nav.page("shops"), label="Реестр магазинов", icon=":material/store:")
        with c3:
            st.page_link(nav.page("econ"), label="Юнит-экономика", icon=":material/payments:")
        with c4:
            st.page_link(nav.page("autoscan"), label="Поиск товаров", icon=":material/travel_explore:")


def page_home() -> None:
    from analitik_importa.demo_data import DEMO_BANNER, demo_inventory_rows, demo_kpi
    from analitik_importa.ui.account import current_user_id, is_demo_mode, require_cabinet_access

    st.session_state["ui_surface"] = "cabinet"
    require_cabinet_access()

    if is_demo_mode():
        st.warning(DEMO_BANNER)

    s = settings()
    b = book()
    shop = (s.shop_name or "Analitik Importa").strip()
    contacts = " · ".join(x for x in (s.shop_phone, s.shop_email) if x)
    page_hero(
        "🏠",
        shop if not is_demo_mode() else f"{shop} · демо",
        f"{datetime.now().strftime('%d.%m.%Y')} · {contacts or 'сводка кабинета: каналы, склад, поиск ниш, продвижение'}"
        + (f" · {s.vat_label()}" if s.vat_pct() is not None else ""),
    )

    top1, top2, top3 = st.columns([3, 1, 1])
    with top2:
        refresh_button("home_refresh")
    with top3:
        if st.button("↻ Sync МП", key="home_sync", help="Снимок остатков и статусы каналов"):
            if is_demo_mode():
                st.toast("В демо sync к API не выполняется", icon="ℹ️")
            else:
                from analitik_importa.sync_service import run_sync

                with st.spinner("Синхронизация…"):
                    result = run_sync(book(), s, pull_orders=True)
                st.toast(f"Sync {result.status}: {result.detail}", icon="✅" if result.status != "error" else "⚠️")
                st.rerun()
    snap = snapshot()
    with top1:
        if not is_demo_mode():
            connections_note(snap)
        else:
            st.caption("Демо: каналы показаны условно, ключи не требуются.")

    if is_demo_mode():
        df = pd.DataFrame(demo_inventory_rows())
        k = demo_kpi()
        urgent = df[df["status"] == "urgent"] if not df.empty else df
        order = df[df["status"] == "order"] if not df.empty else df
        liveish, registered = int(k["channels_live"]), int(k["shops"])
        sales_units = float(k["sold_units"])
        stock_units = float(k["stock_units"])
        stock_value = float(df["value_cost"].sum()) if not df.empty else 0.0
        in_transit = float(df["in_transit"].sum()) if not df.empty else 0.0
        revenue, profit = float(k["revenue"]), float(k["profit"])
        window_days = 14
    else:
        df = inventory_df()
        today = date.today()
        month_start = today.replace(day=1)
        by_mp, errors = load_mp_finance(month_start, today)
        pnl = build_pnl(b, s, month_start, today, by_mp, errors)
        active_df = df[df["active"]] if not df.empty and "active" in df.columns else df
        urgent = active_df[active_df["status"] == STATUS_URGENT] if not active_df.empty else active_df
        order = active_df[active_df["status"] == STATUS_ORDER] if not active_df.empty else active_df
        sales_units = sum(v["units"] for v in snap.ozon_sales.values()) + sum(v["units"] for v in snap.wb_sales.values())
        liveish, registered = _connected_shop_count()
        if registered == 0:
            _render_onboarding()
        stock_units = float(df["physical"].sum()) if not df.empty and "physical" in df.columns else 0.0
        stock_value = float(df["value_cost"].sum()) if not df.empty and "value_cost" in df.columns else 0.0
        in_transit = float(df["in_transit"].sum()) if not df.empty and "in_transit" in df.columns else 0.0
        revenue, profit = pnl.revenue, pnl.net_profit
        window_days = snap.window_days

    # —— Блок 1: сводка ——
    st.markdown("### Сводка")
    kpi_row(
        [
            Kpi(
                "Выручка за месяц",
                fmt_rub(revenue),
                f"прибыль {fmt_rub(profit)}",
                "#10b981" if profit >= 0 else "#dc2626",
            ),
            Kpi("Каналы / магазины", f"{liveish} / {registered}", "живые · в реестре", "#0ea5e9"),
            Kpi(f"Продано за {window_days} дн.", f"{fmt_num(sales_units)} шт", "Ozon + WB", "#4f46e5"),
            Kpi(
                "Остатки",
                f"{fmt_num(stock_units)} шт",
                f"себест. {fmt_rub(stock_value)} · в пути {fmt_num(in_transit)}",
                "#0891b2",
            ),
            Kpi(
                "Нужно заказать",
                f"{len(urgent) + len(order)} SKU",
                f"срочно: {len(urgent)}",
                "#dc2626" if len(urgent) else "#f59e0b" if len(order) else "#10b981",
            ),
        ]
    )
    _render_channel_status_panel()
    _render_alerts_panel()

    # —— Блоки-карточки: поиск ниш / продвижение / аналитика ——
    st.markdown("### Разделы")
    b1, b2, b3 = st.columns(3)
    with b1:
        found = latest_scan()
        niche_hint = "Автопоиск и рейтинг ниш для закупки из Китая."
        if found is not None:
            _, r = found
            niche_hint = (
                f"Последний автопоиск {r.generated_at.astimezone().strftime('%d.%m %H:%M')} · "
                f"топ: {', '.join(n.name for n in r.niches[:3]) or '—'}"
            )
        _click_block(
            emoji="🔍",
            title="Поиск ниш",
            text=niche_hint,
            page_key="niche_search",
            btn_key="home_block_niche",
        )
        if st.button("Рейтинг ниш", key="home_block_rating", width="stretch"):
            _goto("niche_rating")
    with b2:
        _click_block(
            emoji="🚀",
            title="Продвижение",
            text="Ozon Ads и WB. VK Реклама и Яндекс Директ пока внешние кабинеты.",
            page_key="promotion",
            btn_key="home_block_promo",
        )
    with b3:
        _click_block(
            emoji="📊",
            title="Аналитика импорта",
            text="Сводка П&У, юнит-экономика и дефицит — цифры по закупке и марже.",
            page_key="analytics_summary",
            btn_key="home_block_analytics",
        )

    # —— Операционка: быстрые ссылки ——
    st.markdown("### Операционка")
    q1, q2, q3, q4 = st.columns(4)
    with q1:
        st.page_link(nav.page("inventory"), label="Склад", icon=":material/warehouse:")
    with q2:
        st.page_link(nav.page("orders"), label="Заказы", icon=":material/shopping_bag:")
    with q3:
        st.page_link(nav.page("fulfillments"), label="Отгрузки", icon=":material/local_shipping:")
    with q4:
        st.page_link(nav.page("settings"), label="Настройки", icon=":material/settings:")

    # —— Задачи + остатки (компактно) ——
    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.markdown("#### Что сделать сегодня")
            items = 0
            if len(urgent):
                todo(
                    "high",
                    f"Срочно дозаказать: {', '.join(urgent['sku'].head(5))}.",
                    "plan",
                    "План",
                )
                items += 1
            if len(order):
                todo("mid", f"Пора заказывать: {', '.join(order['sku'].head(5))}.", "plan", "План")
                items += 1
            if not is_demo_mode():
                active_df = df[df["active"]] if not df.empty and "active" in df.columns else df
                empty = active_df[(active_df["status"] == STATUS_EMPTY)] if not active_df.empty else active_df
                if len(empty):
                    todo("info", f"Нет в наличии: {len(empty)} SKU.", "inventory", "Остатки")
                    items += 1
                no_cost = [p["sku"] for p in b.products() if p["active"] and not p["cost_rub"]]
                if no_cost:
                    todo("info", f"Нет себестоимости у {len(no_cost)} товаров.", "catalog", "Каталог")
                    items += 1
                if not snap.connected.get("wb"):
                    todo("info", "Wildberries не подключён.", "channels", "Каналы")
                    items += 1
            if not items:
                todo("ok", "Срочных задач нет." if not is_demo_mode() else "Демо: срочных задач нет.", "inventory", "Остатки")

        if not df.empty:
            with st.container(border=True):
                st.markdown("#### Остатки" + (" · демо" if is_demo_mode() else ""))
                st.dataframe(
                    df[["sku", "name", "physical"]].sort_values("physical", ascending=False).head(12),
                    hide_index=True,
                    width="stretch",
                    column_config={"sku": "Артикул", "name": "Товар", "physical": "Шт"},
                )
                st.page_link(nav.page("inventory"), label="Весь склад", icon=":material/warehouse:")

    with right:
        with st.container(border=True):
            st.markdown("#### Месяц в цифрах")
            if is_demo_mode():
                fin = pd.DataFrame(
                    [
                        ("Выручка (продажи)", revenue),
                        ("Комиссии маркетплейсов", -round(revenue * 0.15)),
                        ("Логистика маркетплейсов", -18000),
                        ("Себестоимость проданных товаров", -round(revenue * 0.45)),
                        ("Чистая прибыль", profit),
                    ],
                    columns=["Статья", "₽"],
                )
                st.dataframe(
                    fin,
                    hide_index=True,
                    width="stretch",
                    column_config={"₽": st.column_config.NumberColumn(format="%.0f")},
                )
            else:
                fin = pd.DataFrame(pnl.lines(), columns=["Статья", "₽"])
                keep = {
                    "Выручка (продажи)",
                    "Комиссии маркетплейсов",
                    "Логистика маркетплейсов",
                    "Себестоимость проданных товаров",
                    "Чистая прибыль",
                }
                st.dataframe(
                    fin[fin["Статья"].isin(keep)],
                    hide_index=True,
                    width="stretch",
                    column_config={"₽": st.column_config.NumberColumn(format="%.0f")},
                )
            st.page_link(nav.page("analytics_summary"), label="Открыть сводку", icon=":material/dashboard:")

        with st.container(border=True):
            st.markdown("#### Выгодно закупать")
            if is_demo_mode():
                from analitik_importa.demo_data import demo_niche_rows

                for n in demo_niche_rows():
                    color = VERDICT_COLOR.get(n["verdict"], "#94a3b8")
                    st.markdown(
                        f'<div class="alert-row"><b style="min-width:34px;color:{color}">{n["score"]:.0f}</b>'
                        f'<span style="flex:1">{html.escape(n["name"])}</span>'
                        f'{badge(VERDICT_RU.get(n["verdict"], n["verdict"]), color)}</div>',
                        unsafe_allow_html=True,
                    )
            else:
                found = latest_scan()
                if found is None:
                    st.caption("Автопоиск ещё не запускался.")
                else:
                    _, r = found
                    for n in r.niches[:5]:
                        color = VERDICT_COLOR[n.verdict]
                        st.markdown(
                            f'<div class="alert-row"><b style="min-width:34px;color:{color}">{n.total:.0f}</b>'
                            f'<span style="flex:1">{html.escape(n.name)}</span>{badge(VERDICT_RU[n.verdict], color)}</div>',
                            unsafe_allow_html=True,
                        )
            st.page_link(nav.page("autoscan"), label="Автопоиск товаров", icon=":material/travel_explore:")
