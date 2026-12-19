"""Brand logos for sales-channel nav links (CSS only — no DOM MutationObserver).

Injecting <img> into Streamlit's React sidebar breaks click handlers.
Instead we paint logos via background-image on links matched by url_path.
"""

from __future__ import annotations

import base64
from pathlib import Path

from analitik_importa.config import ROOT_DIR

LOGOS_DIR = ROOT_DIR / "assets" / "channels" / "logos"

CHANNEL_LOGOS: dict[str, str] = {
    "ozon": "ozon.png",
    "wb": "wb.png",
    "ym": "ym.png",
    "mega": "mega.png",
    "avito": "avito.png",
    "aliexpress": "aliexpress.png",
    "vk": "vk.png",
    "ebay": "ebay.png",
    "amazon": "amazon.png",
    "site": "site.png",
}

CHANNEL_COLORS: dict[str, str] = {
    "ozon": "#005bff",
    "wb": "#cb11ab",
    "ym": "#ffcc00",
    "mega": "#00a34d",
    "avito": "#00aaff",
    "aliexpress": "#ff4747",
    "vk": "#0077ff",
    "ebay": "#e53238",
    "amazon": "#ff9900",
    "site": "#2968bd",
}

# Совместимость: секции-заголовки больше не несут логотипы (бренды — пункты меню).
MAIN_CHANNEL_SECTION_LOGOS: dict[str, str] = {}

# url_path → brand key (лендинги в «Каналы продаж»)
SIDEBAR_PATH_LOGOS: dict[str, str] = {
    "channel_mega": "mega",
    "channel_wb": "wb",
    "channel_ozon": "ozon",
    "channel_ym": "ym",
    "channel_aliexpress": "aliexpress",
    "channel_vk": "vk",
    "channel_avito": "avito",
    "channel_ebay": "ebay",
    "channel_amazon": "amazon",
}

# Те же 6 + авито/ebay/amazon для тестов/карточек
MAIN_CHANNEL_LINK_LOGOS: dict[str, str] = {
    "Мегамаркет": "mega",
    "Wildberries": "wb",
    "OZON": "ozon",
    "Яндекс.Маркет": "ym",
    "AliExpress": "aliexpress",
    "ВКонтакте": "vk",
    "Авито": "avito",
    "eBay": "ebay",
    "Amazon": "amazon",
}

CHANNEL_NESTED_PATHS: tuple[str, ...] = ()


def logo_path(key: str) -> Path | None:
    name = CHANNEL_LOGOS.get(key)
    if not name:
        return None
    path = LOGOS_DIR / name
    return path if path.is_file() else None


def logo_data_uri(key: str) -> str | None:
    path = logo_path(key)
    if path is None:
        return None
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def sidebar_logo_css() -> str:
    """CSS-only brand marks on channel nav links + no View-less clipping."""
    rules: list[str] = [
        """
[data-testid="stSidebarNav"] li { margin: 0 !important; padding: 0 !important; }
.ai-sec-ico { display: none !important; }
[data-testid="stSidebarNavViewButton"] { display: none !important; }
section[data-testid="stSidebar"],
[data-testid="stSidebar"] {
  position: relative !important;
  height: 100vh !important;
  max-height: 100vh !important;
  overflow-x: hidden !important;
  overflow-y: auto !important;
  z-index: 100 !important;
  flex-shrink: 0 !important;
}
[data-testid="stSidebar"] [data-testid="stSidebarContent"],
[data-testid="stSidebarNav"],
[data-testid="stSidebarNavItems"] {
  overflow: visible !important;
  max-height: none !important;
  height: auto !important;
}
[data-testid="stAppViewContainer"] {
  height: 100vh !important;
  max-height: 100vh !important;
  overflow: hidden !important;
}
[data-testid="stAppViewContainer"] > section.main,
section[data-testid="stMain"],
[data-testid="stMain"],
.main {
  height: 100vh !important;
  max-height: 100vh !important;
  min-height: 0 !important;
  overflow-y: auto !important;
  overflow-x: hidden !important;
  flex: 1 1 auto !important;
}
header[data-testid="stNavSectionHeader"] {
  cursor: pointer !important;
  user-select: none;
  pointer-events: auto !important;
}
/* Brand logo instead of emoji on channel landing links */
[data-testid="stSidebarNavLink"].ai-brand-link {
  gap: 0.45rem !important;
}
"""
    ]
    for path_key, brand in SIDEBAR_PATH_LOGOS.items():
        uri = logo_data_uri(brand)
        if not uri:
            continue
        # Match Streamlit href ending with /channel_wb (and query variants)
        rules.append(
            f"""
[data-testid="stSidebarNavLink"][href$="/{path_key}"],
[data-testid="stSidebarNavLink"][href*="/{path_key}?"] {{
  position: relative;
}}
[data-testid="stSidebarNavLink"][href$="/{path_key}"] > span:first-of-type > span:first-of-type,
[data-testid="stSidebarNavLink"][href*="/{path_key}?"] > span:first-of-type > span:first-of-type {{
  width: 16px !important;
  height: 16px !important;
  min-width: 16px !important;
  background: #fff url("{uri}") center / contain no-repeat !important;
  border-radius: 3px !important;
  font-size: 0 !important;
  line-height: 0 !important;
  color: transparent !important;
  overflow: hidden !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  box-shadow: 0 0 0 1px rgba(255,255,255,0.12);
}}
[data-testid="stSidebarNavLink"][href$="/{path_key}"] > span:first-of-type > span:first-of-type *,
[data-testid="stSidebarNavLink"][href*="/{path_key}?"] > span:first-of-type > span:first-of-type * {{
  opacity: 0 !important;
  font-size: 0 !important;
}}
"""
        )
    return "\n".join(rules)


def sidebar_section_logo_js() -> str:
    """No-op: keep React nav clicks intact."""
    return ""
