"""Catalog import/export, prices & stocks grid, marketplace feeds."""

from __future__ import annotations

import csv
import io

import pandas as pd
import streamlit as st

from analitik_importa.ui.common import book, page_hero, snapshot
from analitik_importa.ui.stock import inventory_df


def page_import_export() -> None:
    page_hero("📥", "Импорт / Экспорт", "Выгрузка и загрузка каталога CSV (артикул, имя, себестоимость).")
    b = book()
    products = b.products()
    df = pd.DataFrame(products)
    if not df.empty:
        buf = io.StringIO()
        df[["sku", "name", "cost_rub", "supplier", "active"]].to_csv(buf, index=False)
        st.download_button("Скачать каталог CSV", buf.getvalue(), file_name="catalog.csv", mime="text/csv")
    uploaded = st.file_uploader("Загрузить CSV", type=["csv"])
    if uploaded is not None:
        text = uploaded.getvalue().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        n = 0
        for row in reader:
            sku = (row.get("sku") or row.get("Артикул") or "").strip()
            if not sku:
                continue
            name = (row.get("name") or row.get("Название") or "").strip()
            b.upsert_product(sku, name)
            fields = {}
            if "cost_rub" in row and row["cost_rub"] not in (None, ""):
                fields["cost_rub"] = float(row["cost_rub"])
            if "supplier" in row:
                fields["supplier"] = row["supplier"]
            if fields:
                b.update_product(sku, **fields)
            n += 1
        st.success(f"Обработано строк: {n}")


def page_prices_stocks() -> None:
    page_hero("🏷️", "Цены и остатки", "Сводная таблица цен и остатков по каналам.")
    df = inventory_df()
    if df.empty:
        st.info("Нет товаров. Подключите Ozon/WB или заведите каталог.")
        return
    cols = [c for c in ["sku", "name", "price", "cost_rub", "own", "ozon_fbo", "ozon_fbs", "wb", "physical", "status"] if c in df.columns]
    st.dataframe(df[cols], hide_index=True, width="stretch", height=520)


def page_feeds() -> None:
    page_hero("📤", "Товарные выгрузки", "Подготовка фидов для маркетплейсов (YML/CSV заготовка).")
    df = inventory_df()
    if df.empty:
        snap = snapshot()
        st.caption("Нет строк инвентаря." + (f" Ошибок МП: {len(snap.errors)}" if snap.errors else ""))
        return
    feed = pd.DataFrame(
        {
            "offer_id": df["sku"],
            "name": df["name"],
            "price": df["price"] if "price" in df.columns else None,
            "stock": df["physical"] if "physical" in df.columns else None,
        }
    )
    st.dataframe(feed, hide_index=True, width="stretch")
    buf = io.StringIO()
    feed.to_csv(buf, index=False)
    st.download_button("Скачать CSV-фид", buf.getvalue(), file_name="feed.csv", mime="text/csv")
    st.caption("Полноценный YML для YM/Мегамаркета — следующий шаг после стабилизации каталога.")
