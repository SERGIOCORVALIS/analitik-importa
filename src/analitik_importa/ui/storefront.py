"""Simple site channel: catalog storefront + one-click order + content pages."""

from __future__ import annotations

import streamlit as st

from analitik_importa.ui.common import book, fmt_rub, page_hero, persist_cabinet_settings, settings, snapshot


def page_storefront() -> None:
    s = settings()
    shop = (s.shop_name or "Сайт").strip()
    page_hero(
        "🖥️",
        shop,
        " · ".join(
            x
            for x in (
                s.shop_phone,
                s.shop_email,
                s.vat_label(),
                "витрина и заказ в один клик",
            )
            if x
        ),
    )
    t_shop, t_orders, t_pages, t_seo = st.tabs(["Витрина", "Заказы сайта", "Страницы", "SEO / robots"])
    b = book()
    snap = snapshot()
    products = [p for p in b.products(active_only=True)]
    prices = {**snap.ozon_price, **snap.wb_price}
    own = b.own_stock() if s.shop_auto_stock or s.shop_forbid_overorder or s.shop_hide_zero_stock else {}

    with t_shop:
        if not products:
            st.info("Добавьте товары в «Каталог» или подключите маркетплейсы.")
        shown = 0
        # Optional: push zero-stock to the end
        if s.shop_move_zero_end and own:
            products = sorted(products, key=lambda p: (own.get(p["sku"], 0) <= 0, p["sku"]))
        for p in products:
            sku = p["sku"]
            stock_qty = int(own.get(sku, 0))
            if s.shop_hide_zero_stock and stock_qty <= 0 and own:
                continue
            price = prices.get(sku) or float(p.get("cost_rub") or 0) * 2.2
            if s.currency_round_whole:
                price = round(float(price))
            vat_note = f" · {s.vat_label()}" if s.vat_pct() is not None else ""
            stock_note = f" · склад {stock_qty} шт" if s.shop_auto_stock or s.shop_forbid_overorder else ""
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.markdown(
                f"**{p['name'] or sku}**  \n`{sku}` · себестоимость {fmt_rub(p.get('cost_rub'))}{vat_note}{stock_note}"
            )
            c2.markdown(f"**{fmt_rub(price)}**")
            with c3:
                with st.popover("Заказать"):
                    name = st.text_input("Имя", key=f"n_{sku}")
                    phone = st.text_input("Телефон", key=f"p_{sku}")
                    qty_kwargs: dict = {"min_value": 1, "value": 1, "key": f"q_{sku}"}
                    if s.shop_forbid_overorder and s.shop_auto_stock and stock_qty > 0:
                        qty_kwargs["max_value"] = max(1, stock_qty)
                    qty = st.number_input("Кол-во", **qty_kwargs)
                    note = ""
                    if s.shop_order_line_comments:
                        note = st.text_input("Комментарий к позиции", key=f"note_{sku}")
                    if st.button("Отправить", key=f"buy_{sku}"):
                        if s.shop_forbid_overorder and stock_qty < int(qty):
                            st.error(
                                f"Нельзя заказать больше, чем есть в наличии "
                                f"(на складе {stock_qty} шт). Измените настройку в «Карточке магазина»."
                            )
                        else:
                            oid = b.add_site_order(
                                sku,
                                int(qty),
                                float(price),
                                customer_name=name,
                                phone=phone,
                                note=note,
                            )
                            if s.shop_auto_stock and s.shop_reserve_on == "create" and int(qty) > 0:
                                try:
                                    b.add_move(sku, int(qty), "writeoff", note=f"Заказ сайта #{oid}")
                                except Exception as exc:
                                    st.warning(f"Заказ создан, но остаток не списан: {exc}")
                            if float(price) * int(qty) == 0 and s.shop_zero_paid:
                                b.set_site_order_status(oid, "paid")
                            persist_cabinet_settings({"SHOP_NEXT_ORDER": int(s.shop_next_order) + 1})
                            st.success(
                                f"Заказ #{oid} принят (номер учёта ≈ {s.shop_next_order}). "
                                "Смотрите во вкладке «Заказы сайта»."
                            )
                            st.rerun()
            shown += 1
        if products and shown == 0 and s.shop_hide_zero_stock:
            st.info("Все товары скрыты: включено «Не показывать товар при нулевом остатке».")

    with t_orders:
        orders = b.site_orders()
        if not orders:
            st.caption("Заказов пока нет.")
        for o in orders:
            c1, c2 = st.columns([4, 1])
            c1.write(
                f"#{o['id']} · {o['created'][:16]} · {o['sku']} × {o['qty']} · "
                f"{fmt_rub(float(o['price_rub']) * int(o['qty']))} · {o.get('customer_name') or 'гость'} · {o['status']}"
            )
            new_status = c2.selectbox(
                "Статус",
                ["new", "paid", "shipped", "cancelled"],
                index=["new", "paid", "shipped", "cancelled"].index(o["status"])
                if o["status"] in ("new", "paid", "shipped", "cancelled")
                else 0,
                key=f"so_{o['id']}",
                label_visibility="collapsed",
            )
            if new_status != o["status"]:
                # Reserve on agree / ship if configured
                if (
                    s.shop_auto_stock
                    and s.shop_reserve_on == "agree"
                    and new_status == "paid"
                    and o["status"] == "new"
                ):
                    try:
                        b.add_move(o["sku"], int(o["qty"]), "writeoff", note=f"Резерв заказа #{o['id']}")
                    except Exception as exc:
                        st.warning(str(exc))
                if (
                    s.shop_auto_stock
                    and s.shop_reserve_on == "ship"
                    and new_status == "shipped"
                    and o["status"] != "shipped"
                ):
                    try:
                        b.add_move(o["sku"], int(o["qty"]), "writeoff", note=f"Отгрузка заказа #{o['id']}")
                    except Exception as exc:
                        st.warning(str(exc))
                b.set_site_order_status(o["id"], new_status)
                st.rerun()

    with t_pages:
        for page in b.site_pages():
            if page["key"] in ("seo", "robots"):
                continue
            with st.expander(page["title"], expanded=False):
                body = st.text_area("Текст", value=page["body"], key=f"page_{page['key']}", height=120)
                if st.button("Сохранить", key=f"save_page_{page['key']}"):
                    b.set_site_page(page["key"], page["title"], body)
                    st.success("Сохранено")

    with t_seo:
        seo = b.get_site_page("seo") or {"title": "SEO", "body": ""}
        robots = b.get_site_page("robots") or {"title": "robots.txt", "body": ""}
        seo_body = st.text_area("SEO (title / description)", value=seo["body"], height=100)
        robots_body = st.text_area("robots.txt", value=robots["body"], height=100)
        domain = st.text_input("Домен (заготовка)", value="", placeholder="shop.example.com")
        if st.button("Сохранить SEO", type="primary"):
            b.set_site_page("seo", "SEO", seo_body)
            b.set_site_page("robots", "robots.txt", robots_body)
            st.success("Сохранено" + (f" · домен {domain}" if domain else ""))
