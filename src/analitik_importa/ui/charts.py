"""Readable Altair charts: labels, legends, units, consistent palette."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from analitik_importa.ui.theme import CHART_PALETTE

PALETTE = CHART_PALETTE


def compare_bar_chart(
    rows: list[dict],
    *,
    category: str = "Показатель",
    current: str = "Текущий",
    previous: str = "Прошлый",
    unit: str = "₽",
    height: int = 320,
) -> None:
    """Grouped bars: current vs previous period with axis title and legend."""
    df = pd.DataFrame(rows)
    if df.empty:
        st.caption("Нет данных для графика.")
        return
    long = df.melt(id_vars=[category], value_vars=[current, previous], var_name="Период", value_name="Значение")
    chart = (
        alt.Chart(long)
        .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            x=alt.X(f"{category}:N", title=None, sort=list(df[category])),
            y=alt.Y("Значение:Q", title=f"Сумма, {unit}", axis=alt.Axis(format=",.0f")),
            color=alt.Color(
                "Период:N",
                title="Период",
                scale=alt.Scale(domain=[current, previous], range=[PALETTE[0], PALETTE[6]]),
                legend=alt.Legend(orient="top"),
            ),
            xOffset="Период:N",
            tooltip=[
                alt.Tooltip(f"{category}:N", title="Показатель"),
                alt.Tooltip("Период:N"),
                alt.Tooltip("Значение:Q", title=f"Сумма ({unit})", format=",.0f"),
            ],
        )
        .properties(height=height)
        .configure_axis(labelFontSize=12, titleFontSize=12, grid=True, gridOpacity=0.25)
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(chart, width="stretch")
    st.caption(f"Единицы: {unit}. Сравнение текущего и прошлого периода.")


def channel_share_chart(share: dict[str, float], *, height: int = 260) -> None:
    if not share:
        st.caption("Нет данных по каналам.")
        return
    df = pd.DataFrame([{"Канал": k, "Доля, %": v} for k, v in share.items()])
    chart = (
        alt.Chart(df)
        .mark_arc(innerRadius=55, cornerRadius=4)
        .encode(
            theta=alt.Theta("Доля, %:Q", stack=True),
            color=alt.Color("Канал:N", scale=alt.Scale(range=PALETTE), legend=alt.Legend(orient="right", title="Канал")),
            tooltip=[
                alt.Tooltip("Канал:N"),
                alt.Tooltip("Доля, %:Q", format=".1f"),
            ],
        )
        .properties(height=height)
    )
    st.altair_chart(chart, width="stretch")
    st.caption("Доля каналов по начислениям, %")


def stacked_pnl_chart(parts: list[tuple[str, float]], *, unit: str = "₽", height: int = 280) -> None:
    rows = [{"Статья": n, "Сумма": round(v, 2)} for n, v in parts if v]
    if not rows:
        st.caption("Нет данных.")
        return
    df = pd.DataFrame(rows)
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadius=3)
        .encode(
            x=alt.X("Сумма:Q", title=f"Сумма, {unit}", axis=alt.Axis(format=",.0f")),
            y=alt.Y("Статья:N", sort="-x", title=None),
            color=alt.Color("Статья:N", scale=alt.Scale(range=PALETTE), legend=None),
            tooltip=[
                alt.Tooltip("Статья:N"),
                alt.Tooltip("Сумма:Q", title=f"Сумма ({unit})", format=",.0f"),
            ],
        )
        .properties(height=height)
        .configure_axis(labelFontSize=12, titleFontSize=12)
    )
    st.altair_chart(chart, width="stretch")
