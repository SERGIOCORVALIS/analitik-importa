"""Design tokens — InSales-class cabinet UX (visual only; own brand/copy)."""

from __future__ import annotations

# Visual tokens aligned with typical InSales admin chrome (not a brand kit copy).
TOKENS = {
    "ink": "#222222",
    "ink_muted": "#737373",
    "ink_soft": "#858a91",
    "bg": "#fafafa",
    "bg_white": "#ffffff",
    "bg_subtle": "#eaeaea",
    "bg_info": "#eef5ff",
    "border": "#eaeaea",
    "border_soft": "#f1f1f1",
    "accent": "#2968bd",
    "accent_bright": "#3d8bf4",
    "accent_soft": "#7094c0",
    # Sidebar (InSales-like dark rail)
    "sidebar": "#2b2d33",
    "sidebar_2": "#3a3d45",
    "sidebar_3": "#23252b",
    "sidebar_text": "#f5f5f5",
    "sidebar_muted": "#9aa0a8",
    "sidebar_hover": "#34373f",
    "sidebar_active": "#3d8bf4",
    "sidebar_divider": "rgba(255,255,255,0.08)",
    "sidebar_font": '"Segoe UI", system-ui, sans-serif',
    "sidebar_item_h": "32px",
    "sidebar_item_pad_x": "10px",
    "sidebar_item_radius": "6px",
    "sidebar_font_size": "13px",
    "sidebar_section_size": "11px",
    "success": "#2f9e44",
    "danger": "#e03131",
    "warning": "#f59f00",
    "avatar": "#a8c5e8",
}

CHART_PALETTE = [
    TOKENS["accent"],
    TOKENS["accent_bright"],
    TOKENS["success"],
    TOKENS["warning"],
    TOKENS["danger"],
    TOKENS["accent_soft"],
    TOKENS["ink_soft"],
    "#8b5cf6",
]
