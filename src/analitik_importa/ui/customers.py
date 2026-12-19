"""Customers CRM MVP from site orders + discount notes."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from analitik_importa.ui.common import book, fmt_num, fmt_rub, page_hero


def page_customers() -> None:
    page_hero("👥", "Клиенты", "Покупатели сайта и контакты из заказов. Скидки — простые правила.")
    t_all, t_disc = st.tabs(["Все клиенты", "Скидки"])
    with t_all:
        rows = book().customers_from_site_orders()
        if not rows:
            st.info("Пока нет клиентов с сайта. Они появятся после заказов витрины.")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Имя": r["name"],
                            "Телефон": r["phone"],
                            "Email": r["email"],
                            "Заказов": r["orders"],
                            "Выручка": r["revenue"],
                        }
                        for r in rows
                    ]
                ),
                hide_index=True,
                width="stretch",
                column_config={"Выручка": st.column_config.NumberColumn(format="%.0f ₽")},
            )
            st.caption(f"Клиентов: {fmt_num(len(rows))} · выручка {fmt_rub(sum(float(r['revenue'] or 0) for r in rows))}")
    with t_disc:
        st.markdown(
            """
            #### Простые правила скидок (MVP)
            - **Новому клиенту** — 5% на первый заказ сайта  
            - **Повторный заказ** — 7% при 2+ заказах  
            - **Опт** — от 10 шт. фиксированная цена из каталога  

            Управление промокодами и сегментами — в следующем релизе.
            """
        )
