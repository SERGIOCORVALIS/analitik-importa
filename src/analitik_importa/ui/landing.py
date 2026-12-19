"""Гость на кабинете (:8502) → редирект на публичную витрину (:8501).

Маркетинговый лендинг живёт только в ``landing/`` (статический сервер на :8501).
Streamlit не показывает howto/витрину — только кабинет после входа/демо/handoff.
"""

from __future__ import annotations

import json

import streamlit as st
import streamlit.components.v1 as components

__all__ = [
    "is_guest_surface",
    "redirect_guest_to_vitrine",
    "render_guest_entry",
    "render_public_landing",
    "render_home_landing",
]


def is_guest_surface() -> bool:
    from analitik_importa.ui.account import current_user_id, is_demo_mode

    return current_user_id() is None and not is_demo_mode()


def redirect_guest_to_vitrine(*, notice: str | None = None) -> None:
    """Увести браузер на PUBLIC_LANDING_URL (:8501). Без лендинга в Streamlit."""
    from analitik_importa.site_urls import resolved_public_landing_url

    st.session_state["ui_surface"] = "cabinet"
    for key in ("open_login_dialog", "open_reg_dialog"):
        st.session_state.pop(key, None)

    href = resolved_public_landing_url()
    msg = notice or "Открываем публичную витрину…"
    components.html(
        f"<script>window.top.location.replace({json.dumps(href)});</script>",
        height=0,
    )
    st.info(msg)
    st.link_button("Перейти на витрину", href, type="primary")
    st.stop()


def render_guest_entry() -> None:
    """Совместимость: раньше рисовала витрину в Streamlit — теперь только редирект."""
    redirect_guest_to_vitrine()


def render_public_landing() -> None:
    redirect_guest_to_vitrine()


def render_home_landing(*, show_demo_cta: bool = True) -> None:
    _ = show_demo_cta
    if is_guest_surface():
        redirect_guest_to_vitrine()
