"""Delivery schemes explanation and settings content."""

from __future__ import annotations

import streamlit as st

from analitik_importa.ui.common import book, page_hero


def page_delivery() -> None:
    page_hero("🚛", "Доставка", "Схемы FBS, FBO и DBS — как возить товар на маркетплейсы и клиентам.")
    st.markdown(
        """
        ### Схемы продаж

        | Схема | Где лежит товар | Кто доставляет | Когда выбирать |
        |---|---|---|---|
        | **FBO** | Склад маркетплейса | МП | Стабильный спрос, хотите скорость |
        | **FBS** | Ваш склад | МП от вашего склада | Тест ниши, меньше заморозки денег |
        | **DBS** | Ваш склад | Вы сами | Свой сайт, крупные/хрупкие товары |

        ### Импорт из Китая
        1. Закупка и карго → ваш склад (раздел «Закупки»).  
        2. Приёмка и себестоимость → «Каталог».  
        3. Отгрузка на FBO/FBS → «Движение товара» / «Отгрузки».  
        4. Следите за дефицитом в «Аналитике».
        """
    )
    page = book().get_site_page("delivery")
    if page:
        with st.expander("Текст для покупателей сайта", expanded=True):
            body = st.text_area("Описание доставки на витрине", value=page["body"], height=120)
            if st.button("Сохранить текст доставки"):
                book().set_site_page("delivery", page["title"], body)
                st.success("Сохранено")
