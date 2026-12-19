"""Unified orders feed, fulfillments, and user tasks."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from analitik_importa.storage import SHOP_CHANNELS, SITE_ORDER_STATUSES
from analitik_importa.ui.common import (
    Kpi,
    badge,
    book,
    fmt_num,
    fmt_rub,
    kpi_row,
    page_hero,
    settings,
    useful_cards,
)
from analitik_importa.ui.theme import CHART_PALETTE


# --------------------------------------------------------------------------- helpers: shops / guides / charts


def connected_shops() -> list[dict[str, Any]]:
    """Registered shops first; .env cabinets only if not already covered by a shop."""
    from analitik_importa.shop_credentials import fingerprint_credentials, fingerprint_settings

    s = settings()
    out: list[dict[str, Any]] = []
    seen_fp: set[str] = set()

    try:
        for shop in book().shops(active_only=True):
            ch_key = shop["channel"]
            ch = SHOP_CHANNELS.get(ch_key, ch_key)
            fp = fingerprint_credentials(ch_key, shop.get("credentials") or {})
            if fp:
                seen_fp.add(fp)
            out.append(
                {
                    "channel": ch,
                    "channel_key": ch_key,
                    "name": shop["name"],
                    "source": f"реестр · {shop.get('status') or '—'}",
                    "connected": shop.get("status") == "connected",
                    "shop_id": shop["id"],
                }
            )
    except Exception:
        pass

    def _env_row(channel_key: str, channel: str, name: str, source: str) -> None:
        fp = fingerprint_settings(s, channel_key)
        if fp and fp in seen_fp:
            return
        if fp:
            seen_fp.add(fp)
        out.append(
            {
                "channel": channel,
                "channel_key": channel_key,
                "name": name,
                "source": source,
                "connected": True,
                "shop_id": None,
            }
        )

    if s.wb_api_token:
        _env_row("wb", "Wildberries", "Wildberries (.env)", "API-ключ WB в .env")
    if s.ozon_client_id and s.ozon_api_key:
        _env_row("ozon", "Ozon", f"Ozon · Client-Id {s.ozon_client_id} (.env)", "API-ключи Ozon в .env")
    if s.ym_api_token and s.ym_campaign_id:
        _env_row("ym", "Яндекс.Маркет", f"Яндекс.Маркет · кампания {s.ym_campaign_id} (.env)", "Api-Key YM в .env")
    if s.megamarket_token:
        _env_row("mega", "Мегамаркет", "Мегамаркет (.env)", "токен Мегамаркет в .env")
    if s.avito_client_id and s.avito_client_secret:
        _env_row("avito", "Авито", "Авито (.env)", "Avito credentials в .env")

    from analitik_importa.tenant import LEGACY_TENANT_ID, current_tenant_id

    if not any(x.get("channel_key") == "site" for x in out) and current_tenant_id() == LEGACY_TENANT_ID:
        out.append(
            {
                "channel": "Сайт",
                "channel_key": "site",
                "name": "Своя витрина",
                "source": "заказы с витрины",
                "connected": True,
                "shop_id": None,
            }
        )
    return out


def render_connected_shops_panel(*, title: str = "Подключённые магазины") -> list[dict[str, Any]]:
    shops = connected_shops()
    st.markdown(f"#### {title}")
    st.caption(
        "Список строится по введённым API-ключам в «Мой магазин» / «Регистрации магазинов» "
        "и по заказам витрины «Сайт». Без ключа канал не попадает в ленту данных."
    )
    if not shops:
        st.info("Магазины не подключены. Добавьте ключи WB / Ozon в настройках каналов.")
        return shops
    bits = []
    for sh in shops:
        color = "#2f9e44" if sh["connected"] else "#858a91"
        label = f"● {sh['channel']}: {sh['name']}"
        bits.append(badge(label, color))
    st.markdown(" ".join(bits), unsafe_allow_html=True)
    with st.expander("Детали подключений", expanded=False):
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Канал": sh["channel"],
                        "Магазин": sh["name"],
                        "Источник": sh["source"],
                        "Статус": "подключён" if sh["connected"] else "черновик / ошибка",
                    }
                    for sh in shops
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    return shops


def section_instruction(body: str, cards: list[tuple[str, str, str]], *, expanded: bool = True) -> None:
    with st.expander("Инструкция к разделу", expanded=expanded):
        st.markdown(body)
        useful_cards(cards)


def line_dynamics_chart(
    df: pd.DataFrame,
    *,
    date_col: str,
    value_col: str,
    title: str,
    y_title: str,
    color: str | None = None,
) -> None:
    st.markdown(f"**{title}**")
    if df.empty or date_col not in df.columns or value_col not in df.columns:
        st.caption("Недостаточно данных для линейного графика — появятся после заказов / движений.")
        return
    plot = df[[date_col, value_col]].dropna().copy()
    if plot.empty:
        st.caption("Нет точек для оси времени.")
        return
    plot[date_col] = pd.to_datetime(plot[date_col], errors="coerce")
    plot = plot.dropna(subset=[date_col]).sort_values(date_col)
    stroke = color or CHART_PALETTE[0]
    chart = (
        alt.Chart(plot)
        .mark_area(line={"color": stroke}, color=stroke, opacity=0.22)
        .encode(
            x=alt.X(f"{date_col}:T", title="Время"),
            y=alt.Y(f"{value_col}:Q", title=y_title, axis=alt.Axis(format=",.0f")),
            tooltip=[
                alt.Tooltip(f"{date_col}:T", title="Дата"),
                alt.Tooltip(f"{value_col}:Q", title=y_title, format=",.0f"),
            ],
        )
        .properties(height=240)
        .configure_axis(labelFontSize=12, titleFontSize=12, grid=True, gridOpacity=0.25)
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(chart, width="stretch")
    st.caption("Ось X — время, ось Y — значение. Данные только из API и учёта.")


def donut_chart(counts: dict[str, float], *, title: str, unit: str = "шт") -> None:
    st.markdown(f"**{title}**")
    clean = {k: float(v) for k, v in counts.items() if v}
    if not clean:
        st.caption("Нет данных для круговой диаграммы.")
        return
    total = sum(clean.values()) or 1.0
    df = pd.DataFrame(
        [{"Сегмент": k, "Значение": v, "Доля, %": round(v / total * 100, 1)} for k, v in clean.items()]
    )
    chart = (
        alt.Chart(df)
        .mark_arc(innerRadius=58, cornerRadius=4)
        .encode(
            theta=alt.Theta("Значение:Q", stack=True),
            color=alt.Color(
                "Сегмент:N",
                scale=alt.Scale(range=CHART_PALETTE),
                legend=alt.Legend(orient="right", title="Магазин / канал"),
            ),
            tooltip=[
                alt.Tooltip("Сегмент:N", title="Канал"),
                alt.Tooltip("Значение:Q", title=unit, format=",.0f"),
                alt.Tooltip("Доля, %:Q", format=".1f"),
            ],
        )
        .properties(height=260)
    )
    st.altair_chart(chart, width="stretch")
    st.caption(f"Donut: доля по магазинам / каналам, единицы — {unit}.")


def orders_warehouse_summary(order_rows: list[dict], days: int) -> None:
    st.markdown("#### Общий вид: заказы и склад")
    st.caption(
        "Сводка в одном блоке — как в кабинете селлера: продажи по ленте заказов "
        "рядом с остатками на своём складе и на маркетплейсах."
    )
    from analitik_importa.ui.stock import inventory_df

    inv = inventory_df()
    ship_n = 0
    own = ozon_fbo = wb = 0
    if not inv.empty:
        own = int(inv["own"].sum()) if "own" in inv.columns else 0
        ozon_fbo = int(inv["ozon_fbo"].sum()) if "ozon_fbo" in inv.columns else 0
        wb = int(inv["wb"].sum()) if "wb" in inv.columns else 0
        if "action" in inv.columns:
            ship_n = int((inv["action"] == "Отгрузить на МП").sum())
    kpi_row(
        [
            Kpi("Заказов в ленте", fmt_num(len(order_rows)), f"за {days} дн.", "#2f6fed"),
            Kpi(
                "Сумма заказов",
                fmt_rub(sum(float(r.get("price") or 0) for r in order_rows)),
                accent="#10b981",
            ),
            Kpi("Свой склад", f"{fmt_num(own)} шт", accent="#0ea5e9"),
            Kpi("На МП (Ozon+WB)", f"{fmt_num(ozon_fbo + wb)} шт", f"Ozon {ozon_fbo} · WB {wb}", "#a855f7"),
            Kpi("К отгрузке SKU", fmt_num(ship_n), "см. «Отгрузки»", "#f59e0b" if ship_n else "#10b981"),
        ]
    )


# --------------------------------------------------------------------------- data


def _ozon_status_label(raw: str) -> str:
    from analitik_importa.orders_feed import ozon_status_label

    return ozon_status_label(raw)


def collect_orders(days: int = 30) -> list[dict]:
    """Unified order lines: WB + Ozon postings + YM + site (all cabinets)."""
    from analitik_importa.orders_feed import collect_orders_data

    site_shop = next(
        (sh["name"] for sh in connected_shops() if sh.get("channel_key") == "site"),
        "Своя витрина",
    )
    return collect_orders_data(
        int(days),
        settings(),
        book(),
        site_shop_name=site_shop,
        on_error=lambda msg: st.warning(msg),
    )


# --------------------------------------------------------------------------- pages


def page_orders() -> None:
    page_hero(
        "🛒",
        "Заказы",
        "Единая лента заказов с маркетплейсов и сайта — обработка продаж в одном окне после закупки из Китая.",
    )
    section_instruction(
        """
**Для чего этот раздел**

Единая лента заказов по подключённым каналам: Wildberries, Ozon и собственный сайт.
Здесь видно, *что* купили, *когда*, *в каком магазине* и в каком статусе — без переключения
между кабинетами маркетплейсов.

**Какие данные показывает**

| Поле | Смысл |
|---|---|
| Дата | День создания отправления / заказа |
| Канал / Магазин | Площадка и кабинет (реестр или .env) |
| Схема | FBO / FBS (Ozon), FBO/FBS (WB) или DBS (сайт) |
| SKU / Название | Артикул и название позиции в отправлении |
| Кол-во / Сумма | Количество и сумма строки |
| Статус | Статус отправления Ozon / WB / сайта |
| Отправление | Номер posting Ozon (если есть) |
| Клиент | Имя / телефон (для заказов с витрины «Сайт») |

**Как пользоваться**

1. Выберите **период** и фильтр **канала**.
2. Смотрите графики динамики и доли магазинов, затем KPI и сводку «заказы + склад».
3. В таблице и карточках ниже — детализация по каждому заказу и магазину.
4. Ключи API задаются в «Регистрации магазинов» / «Мой магазин».
        """,
        [
            ("📦", "Единое окно", "Заказы с разных площадок в одной таблице — как лента селлера."),
            ("🔗", "Ключи API", "Подключите WB/Ozon в каналах продаж, чтобы лента наполнилась."),
            ("🇨🇳", "Китай → склад → МП", "После заказа сверяйте остатки и отгрузки на FBO/FBS."),
        ],
    )

    render_connected_shops_panel()

    days = st.segmented_control("Период", [7, 14, 30, 90], default=30, key="ord_days") or 30
    channel = st.selectbox(
        "Канал",
        ["Все", "Wildberries", "Ozon", "Яндекс.Маркет", "Авито", "Сайт"],
        key="ord_ch",
    )
    rows = collect_orders(int(days))
    if channel != "Все":
        rows = [r for r in rows if r["channel"] == channel]

    orders_warehouse_summary(rows, int(days))

    df = pd.DataFrame(rows)
    c1, c2 = st.columns(2)
    with c1:
        daily = pd.DataFrame()
        if not df.empty and "date" in df.columns:
            tmp = df.copy()
            tmp["_d"] = pd.to_datetime(tmp["date"], errors="coerce")
            tmp = tmp.dropna(subset=["_d"])
            if not tmp.empty:
                daily = (
                    tmp.groupby(tmp["_d"].dt.date)
                    .agg(Заказы=("sku", "count"), Сумма=("price", "sum"))
                    .reset_index()
                    .rename(columns={"_d": "date"})
                )
                daily["date"] = pd.to_datetime(daily["date"])
        line_dynamics_chart(
            daily,
            date_col="date",
            value_col="Заказы",
            title="Динамика заказов по времени",
            y_title="Заказов, шт",
            color=CHART_PALETTE[0],
        )
    with c2:
        if not df.empty and "shop" in df.columns:
            by_shop = df.groupby("shop")["sku"].count().to_dict()
        elif not df.empty and "channel" in df.columns:
            by_shop = df.groupby("channel")["sku"].count().to_dict()
        else:
            by_shop = {}
        donut_chart(by_shop, title="Разбивка заказов по магазинам", unit="заказов")

    kpi_row(
        [
            Kpi("Заказов", fmt_num(len(rows)), f"за {days} дн.", "#2f6fed"),
            Kpi("Сумма", fmt_rub(sum(float(r["price"] or 0) for r in rows)), accent="#10b981"),
            Kpi("Каналы", fmt_num(len({r["channel"] for r in rows})), accent="#0ea5e9"),
        ]
    )
    if not rows:
        st.info(
            "Пока нет строк в ленте. Подключите Wildberries / Ozon API или оформите заказ на витрине «Сайт»."
        )

    st.markdown("#### Лента заказов")
    show_cols = [
        c
        for c in [
            "date",
            "channel",
            "shop",
            "scheme",
            "sku",
            "name",
            "qty",
            "price",
            "status",
            "posting_number",
            "customer",
        ]
        if c in (df.columns if not df.empty else [])
    ]
    st.dataframe(
        df[show_cols] if show_cols else df,
        hide_index=True,
        width="stretch",
        height=360,
        column_config={
            "date": "Дата",
            "channel": "Канал",
            "shop": "Магазин",
            "scheme": "Схема",
            "sku": "Артикул",
            "name": "Товар",
            "qty": "Кол-во",
            "price": st.column_config.NumberColumn("Сумма, ₽", format="%.0f"),
            "status": "Статус",
            "posting_number": "Отправление",
            "customer": "Клиент",
        },
    )

    st.markdown("#### Карточки заказов")
    st.caption("Детализация: магазин по API-ключам, канал, схема, статус и клиент.")
    if rows:
        for i, r in enumerate(rows[:40]):
            shop = r.get("shop") or r.get("channel") or "—"
            with st.expander(
                f"{r.get('date') or '—'} · {shop} · {r.get('sku') or '—'} · {fmt_rub(r.get('price') or 0)}",
                expanded=False,
            ):
                st.markdown(
                    f"""
- **Магазин:** {shop}
- **Канал:** {r.get('channel') or '—'}
- **Схема:** {r.get('scheme') or '—'}
- **SKU:** `{r.get('sku') or '—'}`
- **Сумма:** {fmt_rub(r.get('price') or 0)}
- **Статус:** {r.get('status') or '—'}
- **Клиент:** {r.get('customer') or '—'}
                    """
                )
                if r.get("note"):
                    st.caption(f"Заметка: {r['note']}")
        if len(rows) > 40:
            st.caption(f"Показаны первые 40 из {len(rows)} заказов — полный список в таблице выше.")

    st.caption(
        "Ozon в текущей версии агрегируется по продажам Seller API; детальные отправления "
        "постингов — в следующих релизах. Данные только из подключённых ключей и учёта."
    )


def page_fulfillments() -> None:
    page_hero(
        "🚚",
        "Отгрузки",
        "Список товаров, которые пора отгрузить со своего склада на склады маркетплейсов (FBO/FBS).",
    )
    section_instruction(
        """
**Для чего этот раздел**

Очередь **отгрузок на маркетплейсы**: позиции с вашего склада («own»), по которым система
рекомендует действие «Отгрузить на МП». Это звено между закупкой из Китая / приёмкой
и продажами на Ozon, Wildberries и других каналах — в духе раздела «Отгрузки» у селлерских кабинетов.

**Какие данные показывает**

| Поле | Смысл |
|---|---|
| SKU / Название | Товар из каталога |
| Магазин / канал | Куда везти — по остаткам и подключённым API |
| own | Остаток на вашем складе |
| ozon_fbo / wb | Остатки на складах маркетплейсов |
| per_day / days_cover | Темп продаж и покрытие днями |
| action | Рекомендация «Отгрузить на МП» |

**Как пользоваться**

1. Смотрите donut «куда отгружать» и линию динамики фактических отгрузок из учёта.
2. В таблице — только позиции с рекомендацией отгрузки.
3. Оформите факт в **«Движение товара»** (тип «Отгрузка на склад маркетплейса»).
4. Магазины определяются по API-ключам и реестру подключений.
        """,
        [
            ("📥", "Со склада на МП", "Отгружайте то, что уже принято после Китая и нужно на FBO/FBS."),
            ("⏱️", "Покрытие днями", "Мало дней на МП при наличии own — пора везти."),
            ("📋", "Движение товара", "Фиксируйте отгрузку в учёте, чтобы остатки не разъехались."),
        ],
    )

    shops = render_connected_shops_panel(title="Магазины для отгрузок")

    from analitik_importa.ui.stock import inventory_df

    df = inventory_df()
    if df.empty:
        st.info(
            "Нет данных по остаткам. Добавьте товары в каталог и подключите каналы — "
            "тогда здесь появятся рекомендации по отгрузке."
        )
        return

    ship = df[df["action"] == "Отгрузить на МП"] if "action" in df.columns else df.iloc[0:0]

    # Infer destination shop for each SKU needing shipment.
    dest_rows: list[dict] = []
    for _, row in ship.iterrows():
        targets: list[str] = []
        oz = float(row.get("ozon_fbo") or 0)
        wb = float(row.get("wb") or 0)
        own = float(row.get("own") or 0)
        # Prefer MP with lower cover / stock when own is available.
        if own > 0:
            if oz <= wb:
                targets.append("Ozon")
            if wb <= oz:
                targets.append("Wildberries")
            if not targets:
                targets = ["Ozon", "Wildberries"]
        shop_name = ", ".join(targets) if targets else "—"
        # Prefer registered shop names when connected.
        named = []
        for t in targets:
            key = "ozon" if t == "Ozon" else "wb" if t == "Wildberries" else ""
            match = next((s for s in shops if s.get("channel_key") == key), None)
            named.append(match["name"] if match else t)
        dest_rows.append(
            {
                **{k: row.get(k) for k in ("sku", "name", "own", "ozon_fbo", "wb", "per_day", "days_cover", "action")},
                "shop": " · ".join(named) if named else shop_name,
                "channel": shop_name,
            }
        )
    ship_view = pd.DataFrame(dest_rows) if dest_rows else ship.copy()
    if not ship_view.empty and "shop" not in ship_view.columns:
        ship_view["shop"] = "—"
        ship_view["channel"] = "—"

    # Charts
    moves = [m for m in book().moves(limit=800) if m.get("kind") == "to_mp"]
    move_df = pd.DataFrame(moves) if moves else pd.DataFrame(columns=["dt", "qty", "mp"])
    c1, c2 = st.columns(2)
    with c1:
        if not move_df.empty:
            tmp = move_df.copy()
            tmp["dt"] = pd.to_datetime(tmp["dt"], errors="coerce")
            tmp["shipped"] = tmp["qty"].abs()
            daily = tmp.dropna(subset=["dt"]).groupby(tmp["dt"].dt.date)["shipped"].sum().reset_index()
            daily = daily.rename(columns={"dt": "date", "shipped": "Отгружено"})
            daily["date"] = pd.to_datetime(daily["date"])
            line_dynamics_chart(
                daily,
                date_col="date",
                value_col="Отгружено",
                title="Динамика отгрузок на МП (из учёта)",
                y_title="Отгружено, шт",
                color=CHART_PALETTE[2],
            )
        else:
            line_dynamics_chart(
                pd.DataFrame(),
                date_col="date",
                value_col="Отгружено",
                title="Динамика отгрузок на МП (из учёта)",
                y_title="Отгружено, шт",
            )
    with c2:
        if not ship_view.empty and "channel" in ship_view.columns:
            # Count SKU mentions per destination token
            counts: dict[str, float] = {}
            for ch in ship_view["channel"].fillna(""):
                for part in str(ch).split(","):
                    p = part.strip()
                    if p and p != "—":
                        counts[p] = counts.get(p, 0) + 1
            if not counts and "shop" in ship_view.columns:
                counts = ship_view["shop"].value_counts().to_dict()
        else:
            counts = {}
        if not counts and not move_df.empty and "mp" in move_df.columns:
            counts = (
                move_df["mp"]
                .fillna("не указан")
                .map(lambda x: {"ozon": "Ozon", "wb": "Wildberries"}.get(str(x), str(x) or "не указан"))
                .value_counts()
                .to_dict()
            )
        donut_chart(counts, title="Куда отгружать / куда уже отгружали", unit="SKU / движений")

    kpi_row(
        [
            Kpi("SKU к отгрузке", fmt_num(len(ship_view)), accent="#f59e0b" if len(ship_view) else "#10b981"),
            Kpi(
                "На своём складе (очередь)",
                f"{fmt_num(int(ship_view['own'].sum()) if not ship_view.empty and 'own' in ship_view.columns else 0)} шт",
                accent="#0ea5e9",
            ),
            Kpi(
                "Движений to_mp",
                fmt_num(len(moves)),
                "из журнала учёта",
                "#2f6fed",
            ),
        ]
    )

    st.markdown("#### Очередь отгрузок")
    cols = [c for c in ["sku", "name", "shop", "channel", "own", "ozon_fbo", "wb", "per_day", "days_cover", "action"] if c in ship_view.columns]
    st.dataframe(ship_view[cols] if cols else ship_view, hide_index=True, width="stretch")
    if ship_view.empty:
        st.success("Срочных отгрузок нет — остатки на маркетплейсах в норме или нет сигнала «Отгрузить на МП».")
    else:
        st.markdown("#### Карточки отгрузок")
        for _, r in ship_view.head(30).iterrows():
            with st.expander(
                f"{r.get('sku')} · {r.get('shop') or r.get('channel') or '—'} · own {int(r.get('own') or 0)}",
                expanded=False,
            ):
                st.markdown(
                    f"""
- **Магазин / направление:** {r.get('shop') or '—'}
- **Канал:** {r.get('channel') or '—'}
- **Товар:** {r.get('name') or '—'}
- **Свой склад:** {int(r.get('own') or 0)} шт
- **Ozon FBO:** {int(r.get('ozon_fbo') or 0)} · **WB:** {int(r.get('wb') or 0)}
- **Продаж/день:** {float(r.get('per_day') or 0):.2f}
- **Хватит, дн.:** {float(r.get('days_cover') or 0):.0f}
- **Действие:** {r.get('action') or '—'}
                    """
                )

    st.caption(
        "После отгрузки создайте движение «Отгрузка на склад маркетплейса» в разделе «Движение товара». "
        "Полный список остатков — в «Остатки» и «Цены и остатки»."
    )


def page_tasks() -> None:
    page_hero("✅", "Задачи", "Лёгкий список задач по заказам, поставкам и каналам.")
    section_instruction(
        """
**Для чего этот раздел**

Операционный чеклист селлера: что сделать по заказам, отгрузкам, закупке из Китая и каналам продаж.
Задачи привязываются к **магазину / каналу**, чтобы не смешивать WB, Ozon и сайт.

**Какие данные показывает**

| Поле | Смысл |
|---|---|
| Задача | Краткое название действия |
| Срок | Дедлайн |
| Канал / магазин | К какому подключению относится |
| Статус | Открыта или закрыта |
| Заметка | Контекст (SKU, поставка, акт и т.п.) |

**Как пользоваться**

1. Добавьте задачу и выберите канал из подключённых магазинов.
2. Смотрите donut по магазинам и динамику создания задач по дням.
3. Закрывайте выполненное кнопкой «Готово».
        """,
        [
            ("✅", "Чеклист", "Держите открытые дела по МП и закупке в одном списке."),
            ("🏪", "По магазинам", "Канал задачи = магазин из API-ключей или реестра."),
            ("📅", "Сроки", "Сортировка по дедлайну помогает не пропустить отгрузку."),
        ],
        expanded=True,
    )

    shops = render_connected_shops_panel(title="Магазины для задач")
    channel_options: list[str] = [""]
    for ch in sorted({sh["channel"] for sh in shops}):
        channel_options.append(ch)
    if "Закупка" not in channel_options:
        channel_options.append("Закупка")

    b = book()
    with st.form("new_task"):
        c1, c2, c3 = st.columns([3, 1, 1])
        title = c1.text_input("Задача")
        due = c2.date_input("Срок", value=date.today() + timedelta(days=3))
        channel = c3.selectbox("Канал / магазин", channel_options, format_func=lambda x: x or "— без канала —")
        shop_for_ch = [sh for sh in shops if sh["channel"] == channel] if channel else []
        shop_pick = ""
        if len(shop_for_ch) > 1:
            shop_pick = st.selectbox(
                "Магазин",
                [""] + [sh["name"] for sh in shop_for_ch],
                format_func=lambda x: x or "— любой —",
                key="task_shop_pick",
            )
        elif len(shop_for_ch) == 1:
            shop_pick = shop_for_ch[0]["name"]
        note = st.text_input("Заметка")
        if st.form_submit_button("Добавить", type="primary") and title.strip():
            full_note = note.strip()
            if shop_pick:
                full_note = f"[{shop_pick}] {full_note}".strip()
            b.add_task(title, due=due, channel=channel, note=full_note)
            st.rerun()

    open_tasks = b.tasks("open")
    done_tasks = b.tasks("done")
    all_for_charts = open_tasks + done_tasks

    c1, c2 = st.columns(2)
    with c1:
        daily = pd.DataFrame()
        if all_for_charts:
            tdf2 = pd.DataFrame(all_for_charts)
            tdf2["_d"] = pd.to_datetime(tdf2["created"], errors="coerce")
            tmp = tdf2.dropna(subset=["_d"])
            if not tmp.empty:
                daily = tmp.groupby(tmp["_d"].dt.date).size().reset_index(name="Задачи")
                daily.columns = ["date", "Задачи"]
                daily["date"] = pd.to_datetime(daily["date"])
        line_dynamics_chart(
            daily,
            date_col="date",
            value_col="Задачи",
            title="Динамика задач по времени",
            y_title="Создано задач, шт",
            color=CHART_PALETTE[1],
        )
    with c2:
        if open_tasks:
            ch_counts = {}
            for t in open_tasks:
                key = t.get("channel") or "Без канала"
                ch_counts[key] = ch_counts.get(key, 0) + 1
            donut_chart(ch_counts, title="Открытые задачи по магазинам / каналам", unit="задач")
        else:
            donut_chart({}, title="Открытые задачи по магазинам / каналам", unit="задач")

    kpi_row(
        [
            Kpi("Открытых", fmt_num(len(open_tasks)), accent="#f59e0b" if open_tasks else "#10b981"),
            Kpi("Закрытых", fmt_num(len(done_tasks)), accent="#64748b"),
            Kpi(
                "Каналов в работе",
                fmt_num(len({t.get("channel") for t in open_tasks if t.get("channel")})),
                accent="#2f6fed",
            ),
        ]
    )

    if not open_tasks:
        st.info("Открытых задач нет.")
    for t in open_tasks:
        shop_hint = ""
        note = t.get("note") or ""
        if note.startswith("[") and "]" in note:
            shop_hint = note[1 : note.index("]")]
        c1, c2 = st.columns([5, 1])
        label = f"**{t['title']}** · {t.get('channel') or '—'} · до {t.get('due') or '—'}"
        if shop_hint:
            label += f" · магазин: {shop_hint}"
        c1.markdown(label)
        if note:
            c1.caption(note)
        if c2.button("Готово", key=f"task_done_{t['id']}"):
            b.set_task_status(t["id"], "done")
            st.rerun()
    with st.expander("Закрытые"):
        st.dataframe(pd.DataFrame(done_tasks), hide_index=True, width="stretch")
