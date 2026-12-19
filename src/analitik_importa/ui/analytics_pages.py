"""InSales-class analytics suite: summary, products, P&L, turnover, deficit, ads, niche search."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from analitik_importa.analytics_metrics import (
    build_deficit,
    build_product_analytics,
    demo_inventory_rows,
    pnl_for_mode,
    previous_period,
    summary_from_pnl,
    turnover_buckets,
)
from analitik_importa.inventory import build_inventory
from analitik_importa.ui import nav
from analitik_importa.ui.common import (
    Kpi,
    book,
    channel_filter,
    demo_toggle,
    fmt_num,
    fmt_pct,
    fmt_rub,
    kpi_row,
    page_hero,
    period_compare_bar,
    settings,
    snapshot,
)
from analitik_importa.ui.charts import channel_share_chart, compare_bar_chart
from analitik_importa.ui.finance import load_mp_finance, period_picker


def _inventory(demo: bool):
    if demo:
        return demo_inventory_rows()
    return build_inventory(book(), snapshot(), settings())


def page_analytics_summary() -> None:
    s = settings()
    page_hero("📊", "Сводка", "Начисления, выкуп, удержания МП, прибыль и зоны внимания за период.")
    demo = demo_toggle("summary_demo")
    d1, d2, p1, p2 = period_compare_bar("summary")
    if not demo:
        with st.spinner("Собираю финансы…"):
            by_mp, errors = load_mp_finance(d1, d2)
            prev_mp, _ = load_mp_finance(p1, p2)
    else:
        by_mp, errors, prev_mp = {}, [], {}
    pnl, fin = pnl_for_mode(book(), s, d1, d2, by_mp, errors, demo=demo)
    prev_pnl, _ = pnl_for_mode(book(), s, p1, p2, prev_mp, [], demo=demo)
    k = summary_from_pnl(pnl)
    pk = summary_from_pnl(prev_pnl)

    def delta(cur: float, prev: float) -> str:
        if prev == 0:
            return "н/д"
        return f"{(cur - prev) / abs(prev) * 100:+.0f}% к прошл."

    kpi_row(
        [
            Kpi("Начисления", fmt_rub(k.accruals), delta(k.accruals, pk.accruals), "#2f6fed"),
            Kpi("Выкуплено", fmt_rub(k.bought_out), f"выкуп {fmt_pct(k.buyout_pct)}", "#10b981"),
            Kpi("Возвраты", fmt_rub(k.returns), accent="#dc2626"),
            Kpi("Комиссия МП", fmt_rub(k.commission), accent="#f59e0b"),
            Kpi("Логистика", fmt_rub(k.logistics), accent="#0ea5e9"),
            Kpi("Маркетинг", fmt_rub(k.marketing), accent="#a855f7"),
            Kpi("Штрафы", fmt_rub(k.penalties), accent="#ef4444"),
            Kpi("Прибыль", fmt_rub(k.profit), delta(k.profit, pk.profit), "#10b981" if k.profit >= 0 else "#dc2626"),
            Kpi("К выплате", fmt_rub(k.payout), f"налог {fmt_rub(k.tax)}", "#243447"),
            Kpi("Себестоимость", fmt_rub(k.cogs), accent="#64748b"),
        ]
    )

    left, right = st.columns([2, 1])
    with left:
        st.markdown("#### Динамика в ценах продавца")
        st.caption(
            f"Заказано ≈ {fmt_rub(k.accruals)} · {fmt_num(k.orders)} заказов · "
            f"{fmt_num(k.units)} шт · средний чек {fmt_rub(k.avg_check)}"
        )
        compare_bar_chart(
            [
                {"Показатель": "Начисления", "Текущий": k.accruals, "Прошлый": pk.accruals},
                {"Показатель": "Выкуплено", "Текущий": k.bought_out, "Прошлый": pk.bought_out},
                {"Показатель": "Прибыль", "Текущий": k.profit, "Прошлый": pk.profit},
                {"Показатель": "Маркетинг", "Текущий": k.marketing, "Прошлый": pk.marketing},
                {"Показатель": "Себестоимость", "Текущий": k.cogs, "Прошлый": pk.cogs},
            ],
            unit="₽",
        )
    with right:
        st.markdown("#### Доля каналов")
        channel_share_chart(k.channel_share)
        st.markdown("#### Зоны внимания")
        if k.attention:
            for a in k.attention:
                st.warning(a)
        else:
            st.success("Критичных зон внимания нет.")
        if st.button("Реклама товаров", width="stretch"):
            st.switch_page(nav.page("analytics_ads"))
        if st.button("Мои расходы", width="stretch"):
            st.switch_page(nav.page("expenses"))
        if st.button("Юнит-экономика", width="stretch"):
            st.switch_page(nav.page("econ"))


def page_product_analytics() -> None:
    s = settings()
    page_hero("📦", "Товарная аналитика", "Продажи, прибыль и метки ABC / ₽₽₽ / XYZ по SKU.")
    demo = demo_toggle("prod_demo")
    d1, d2 = period_picker("prod_an")
    channel = channel_filter("prod_an")
    if not demo:
        by_mp, errors = load_mp_finance(d1, d2)
        for e in errors:
            st.warning(e)
    else:
        by_mp = {}
    pnl, fin = pnl_for_mode(book(), s, d1, d2, by_mp, [], demo=demo)
    inv = _inventory(demo)
    rows = build_product_analytics(inv, fin, book(), channel=None if channel == "Все" else channel)
    df = pd.DataFrame(
        [
            {
                "Артикул": r.sku,
                "Название": r.name,
                "Канал": r.channel,
                "Схема": r.scheme,
                "Метки": r.tags,
                "Продажи, ₽": r.sales_rub,
                "Продажи, шт": r.sales_units,
                "Средний чек": r.avg_check,
                "Прибыль": r.profit,
                "Маржа, %": r.margin_pct,
                "Расходы": r.costs,
                "Себестоимость": r.cogs,
                "Комиссия МП": r.commission,
                "Логистика": r.logistics,
                "Продвижение": r.ads,
            }
            for r in rows
        ]
    )
    st.caption("Метки: ABC — оборот; ₽₽₽ — прибыльность; XYZ — стабильность спроса (прокси по оборачиваемости).")
    st.dataframe(df, hide_index=True, width="stretch", height=min(560, 40 * (len(df) + 1) if len(df) else 120))


def page_pnl_detail() -> None:
    s = settings()
    page_hero("💹", "Прибыль и убытки", "Доходы и расходы с разбивкой по статьям маркетплейса.")
    demo = demo_toggle("pnl_demo")
    d1, d2, p1, p2 = period_compare_bar("pnl_detail")
    if not demo:
        by_mp, errors = load_mp_finance(d1, d2)
        prev_mp, _ = load_mp_finance(p1, p2)
        for e in errors:
            st.warning(e)
    else:
        by_mp, prev_mp = {}, {}
    pnl, fin = pnl_for_mode(book(), s, d1, d2, by_mp, [], demo=demo)
    prev, _ = pnl_for_mode(book(), s, p1, p2, prev_mp, [], demo=demo)
    mode = st.segmented_control("Вид", ["Доходы и расходы", "Маржинальность"], default="Доходы и расходы", key="pnl_view")
    tabs = st.tabs(["Общее", "Начисления", "Логистика", "Обработка", "Эквайринг", "Продвижение", "Штрафы", "Другое", "Мои расходы"])
    k = summary_from_pnl(pnl)
    pk = summary_from_pnl(prev)

    def cmp_table(rows: list[tuple[str, float, float]]) -> None:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Название": n,
                        "Текущий период": c,
                        "Прошлый период": p,
                        "Динамика, %": ((c - p) / abs(p) * 100) if p else None,
                    }
                    for n, c, p in rows
                ]
            ),
            hide_index=True,
            width="stretch",
            column_config={
                "Текущий период": st.column_config.NumberColumn(format="%.0f"),
                "Прошлый период": st.column_config.NumberColumn(format="%.0f"),
                "Динамика, %": st.column_config.NumberColumn(format="%+.1f"),
            },
        )

    with tabs[0]:
        if mode == "Маржинальность":
            cmp_table(
                [
                    ("Выручка", pnl.revenue, prev.revenue),
                    ("Валовая прибыль", pnl.gross_profit, prev.gross_profit),
                    ("Чистая прибыль", pnl.net_profit, prev.net_profit),
                    ("Маржа, %", pnl.margin_pct or 0, prev.margin_pct or 0),
                ]
            )
        else:
            cmp_table([(n, v, dict(prev.lines()).get(n, 0.0)) for n, v in pnl.lines()])
    with tabs[1]:
        cmp_table([("Начисления", k.accruals, pk.accruals), ("Выкуплено", k.bought_out, pk.bought_out), ("Возвраты", k.returns, pk.returns)])
    with tabs[2]:
        cmp_table([("Логистика", k.logistics, pk.logistics)])
    with tabs[3]:
        cmp_table([("Обработка товаров", k.processing, pk.processing)])
    with tabs[4]:
        cmp_table([("Эквайринг", k.acquiring, pk.acquiring)])
    with tabs[5]:
        cmp_table([("Продвижение / маркетинг", k.marketing, pk.marketing)])
    with tabs[6]:
        cmp_table([("Штрафы", k.penalties, pk.penalties)])
    with tabs[7]:
        cmp_table([("Другое", k.other, pk.other), ("Комиссия МП", k.commission, pk.commission)])
    with tabs[8]:
        exp_cur = pnl.expenses
        exp_prev = prev.expenses
        keys = sorted(set(exp_cur) | set(exp_prev))
        cmp_table([(k_, exp_cur.get(k_, 0.0), exp_prev.get(k_, 0.0)) for k_ in keys] or [("Нет расходов", 0.0, 0.0)])
        if st.button("Добавить расход"):
            st.switch_page(nav.page("expenses"))


def page_sales_report() -> None:
    page_hero("📈", "Отчёт по продажам", "Заказы, выкуп, отмены и средний чек по каналам.")
    demo = demo_toggle("sales_demo")
    d1, d2, p1, p2 = period_compare_bar("sales")
    s = settings()
    if not demo:
        by_mp, errors = load_mp_finance(d1, d2)
        for e in errors:
            st.warning(e)
    else:
        by_mp = {}
    pnl, fin = pnl_for_mode(book(), s, d1, d2, by_mp, [], demo=demo)
    k = summary_from_pnl(pnl)
    kpi_row(
        [
            Kpi("Заказано", fmt_rub(k.accruals), f"{fmt_num(k.orders)} заказов", "#2f6fed"),
            Kpi("Выкуплено", fmt_rub(k.bought_out), f"{fmt_num(k.units)} шт", "#10b981"),
            Kpi("Средний чек", fmt_rub(k.avg_check), accent="#0ea5e9"),
            Kpi("% выкупа", fmt_pct(k.buyout_pct), accent="#a855f7"),
            Kpi("Возвраты", fmt_rub(k.returns), accent="#dc2626"),
        ]
    )
    rows = [{"Канал": name, "Выручка": m.revenue, "Возвраты": m.returns, "Комиссия": m.commission, "Логистика": m.logistics, "К выплате": m.payout} for name, m in fin.items()]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def page_turnover() -> None:
    page_hero("🔄", "Оборачиваемость", "Заканчиваются, избыток и закончились — прогноз и к поставке.")
    demo = demo_toggle("turn_demo")
    buckets = turnover_buckets(_inventory(demo))
    xyz = st.segmented_control("XYZ-фильтр", ["Все", "X", "Y", "Z"], default="Все", key="xyz_f")
    tabs = st.tabs(["Все", "Заканчиваются", "Избыточные", "Закончились"])
    mapping = [("all", tabs[0]), ("ending", tabs[1]), ("excess", tabs[2]), ("empty", tabs[3])]
    for key, tab in mapping:
        with tab:
            data = buckets[key]
            df = pd.DataFrame(data)
            if df.empty:
                st.caption("Нет позиций в этой группе.")
            else:
                st.dataframe(
                    df.rename(
                        columns={
                            "sku": "Артикул",
                            "name": "Название",
                            "status": "Статус",
                            "physical": "Остаток",
                            "per_day": "Продаж/день",
                            "days_cover": "Хватит, дн.",
                            "missed": "Упущено (7д)",
                            "forecast": "Прогноз",
                            "to_supply": "К поставке",
                            "sales": "Продажи",
                        }
                    ),
                    hide_index=True,
                    width="stretch",
                )
    _ = xyz  # reserved for richer XYZ when daily series available


def page_deficit() -> None:
    page_hero("⚠️", "Дефицит товаров", "Прогноз окончания остатков на складах маркетплейса и что отгрузить.")
    demo = demo_toggle("def_demo")
    t_mp, t_own = st.tabs(["На складах маркетплейса", "На моих складах"])
    inv = _inventory(demo)
    rows = build_deficit(inv, horizon_days=30)
    with t_mp:
        df = pd.DataFrame(
            [
                {
                    "Артикул": r.sku,
                    "Название": r.name,
                    "Канал": r.channel,
                    "Продажи за 30 дней": r.sales_30,
                    "Остатки на МП": r.stock_mp,
                    "Прогноз, дн.": r.forecast_days,
                    "Отгрузить со склада": r.to_ship,
                    "Статус": r.status,
                }
                for r in rows
            ]
        )
        st.dataframe(df, hide_index=True, width="stretch")
    with t_own:
        own = [i for i in inv if int(i.get("own") or 0) > 0]
        st.dataframe(
            pd.DataFrame(
                [{"Артикул": i["sku"], "Название": i.get("name"), "Свой склад": i["own"], "Продаж/день": i["per_day"], "Статус": i["status"]} for i in own]
            ),
            hide_index=True,
            width="stretch",
        )


def page_analytics_ads() -> None:
    page_hero("📢", "Реклама товаров", "ДРР, CPC, CPO и заказы с рекламы. Управление кампаниями — в разделе Ozon Ads.")
    demo = demo_toggle("ads_an_demo")
    d1, d2, _, _ = period_compare_bar("ads_an")
    if demo:
        df = pd.DataFrame(
            [
                {"Название": "Трафареты · powerbank", "Статус": "active", "ABC": "A", "Тип": "CPC", "Заказы, ₽": 186000, "Заказы шт.": 92, "Валовая прибыль, ₽": 41000, "Расходы, ₽": 28500, "ДРР, %": 15.3, "Показы": 420000, "Клики": 8100, "CTR, %": 1.9, "CPC, ₽": 3.5, "CPO, ₽": 310},
                {"Название": "Вывод в топ · earbuds", "Статус": "active", "ABC": "B", "Тип": "CPO", "Заказы, ₽": 94000, "Заказы шт.": 61, "Валовая прибыль, ₽": 18000, "Расходы, ₽": 21000, "ДРР, %": 22.3, "Показы": 210000, "Клики": 4200, "CTR, %": 2.0, "CPC, ₽": 5.0, "CPO, ₽": 344},
            ]
        )
        st.dataframe(df, hide_index=True, width="stretch")
        kpi_row(
            [
                Kpi("Активные кампании", "2", accent="#2f6fed"),
                Kpi("Заказы с рекламы", "280 000 ₽", "153 шт", "#10b981"),
                Kpi("ДРР", "17.7 %", accent="#f59e0b"),
            ]
        )
    else:
        st.info("Подключите Ozon Performance API в Настройках, затем откройте «Реклама Ozon» для управления ставками.")
        if st.button("Открыть рекламу Ozon", type="primary"):
            st.switch_page(nav.page("ads"))
        st.caption(f"Период отчёта: {d1} — {d2}")


def page_visit_sources() -> None:
    page_hero("🧭", "Источники посещений", "Откуда приходит трафик на витрину и карточки (MVP: подсказки по каналам).")
    st.markdown(
        """
        | Источник | Что смотреть | Как улучшить |
        |---|---|---|
        | Ozon / WB поиск | позиции, CTR карточки | название, фото, A+ контент |
        | Реклама МП | ДРР, CPO | ставки и минус-фразы |
        | Сайт | прямые заходы, SEO | лендинг и SEO-шаблоны |
        | VK / Директ | CPL/CPA | см. раздел Продвижение |
        """
    )
    st.caption("Полная сквозная аналитика визитов появится после подключения счётчиков в канале «Сайт».")


def page_niche_search() -> None:
    page_hero("🔍", "Поиск ниши", "Внешняя аналитика категорий + ваш автопоиск импорта из Китая.")
    mp = st.segmented_control("Маркетплейс", ["Ozon", "Wildberries", "Автопоиск Китай→РФ"], default="Автопоиск Китай→РФ", key="niche_mp")
    if mp == "Автопоиск Китай→РФ":
        st.info("Автопоиск проходит пресеты ниш без ключей API (Яндекс Маркет + Amazon public) и считает вердикт брать/тест/нет.")
        if st.button("Открыть автопоиск", type="primary"):
            st.switch_page(nav.page("autoscan"))
        if st.button("Глубокий анализ ниши"):
            st.switch_page(nav.page("analyze"))
        return

    s = settings()
    if s.use_api_stubs:
        st.warning(
            "USE_API_STUBS включён: поиск по категории покажет демонстрационные позиции, "
            "продажи и выручку. Это не ответ MPSTATS и не объём продаж в РФ."
        )
    path = st.text_input("Категория / путь", placeholder="Электроника/Power banks")
    c1, c2 = st.columns(2)
    d1 = c1.date_input("С", value=date.today().replace(day=1), key="niche_d1")
    d2 = c2.date_input("По", value=date.today(), key="niche_d2")
    if st.button("Найти топ ниш", type="primary", disabled=not path.strip()):
        if not s.mpstats_token and not s.use_api_stubs:
            st.error("Нужен MPSTATS_TOKEN в Настройках (или USE_API_STUBS=true для демо).")
            return
        try:
            from analitik_importa.clients.mpstats import MpstatsClient
            from analitik_importa.stubs import stub_mpstats_category

            mp_code = "ozon" if mp == "Ozon" else "wb"
            using_stub = bool(s.use_api_stubs or not s.mpstats_token)
            if using_stub:
                metrics = stub_mpstats_category(mp_code, path, d1=d1.isoformat(), d2=d2.isoformat())
            else:
                metrics = MpstatsClient(s).get_category(mp_code, path, d1=d1.isoformat(), d2=d2.isoformat())
            summary = (
                f"Найдено позиций: {metrics.item_count} · выручка ≈ {fmt_rub(metrics.revenue)} · "
                f"продаж {fmt_num(metrics.sales)}"
            )
            if using_stub:
                st.warning(
                    "MPSTATS в тестовом режиме: позиции, продажи и выручка ниже демонстрационные. "
                    "Это не ответ API и не объём продаж в РФ."
                )
                st.info(summary)
            else:
                st.success(summary)
            rows = []
            for i, listing in enumerate(metrics.top_listings, start=1):
                extra = listing.extra or {}
                score = max(0, min(100, 40 + (extra.get("sales") or 0) / 20 + (extra.get("revenue") or 0) / 50000))
                rows.append(
                    {
                        "#": i,
                        "Товар": listing.title,
                        "Цена": listing.price,
                        "Продажи": extra.get("sales"),
                        "Выручка": extra.get("revenue"),
                        "Балл": round(score, 0),
                    }
                )
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            st.caption("Балл — упрощённая оценка по продажам и выручке. Для импорта добавьте юнит-экономику в «Анализе ниши».")
        except Exception as exc:
            st.error(str(exc))
