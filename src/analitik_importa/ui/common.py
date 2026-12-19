from __future__ import annotations

import html
import math
from dataclasses import dataclass
from datetime import date, timedelta

import streamlit as st

from analitik_importa.config import Settings
from analitik_importa.inventory import STATUS_COLOR, MpSnapshot, collect_snapshot
from analitik_importa.models import Verdict
from analitik_importa.report import VERDICT_BG, VERDICT_COLOR, VERDICT_RU
from analitik_importa.storage import Book
from analitik_importa.ui.theme import TOKENS as T

MP_LABELS = {"wb": "Wildberries", "ozon": "Ozon", "ym": "Яндекс Маркет", "avito": "Avito"}

CSS = f"""
<style>
  :root {{
    --ai-ink: {T["ink"]};
    --ai-muted: {T["ink_muted"]};
    --ai-bg: {T["bg"]};
    --ai-white: {T["bg_white"]};
    --ai-border: {T["border"]};
    --ai-accent: {T["accent"]};
    --ai-accent-bright: {T["accent_bright"]};
    --ai-sidebar: {T["sidebar"]};
    --ai-sidebar-2: {T["sidebar_2"]};
    --ai-info: {T["bg_info"]};
  }}
  .block-container {{ padding-top: 1rem; max-width: 1520px; padding-bottom: 5rem; }}
  /*
    Скролл кабинета: сайдбар и main — flex-соседи.
    Скроллится ТОЛЬКО main (overflow-y: auto). Сайдбар не position:fixed —
    иначе после collapse/expand Streamlit ломает раскладку и main теряет скролл.
  */
  html, body, [data-testid="stApp"] {{
    height: 100% !important;
    max-height: 100vh !important;
    overflow: hidden !important;
  }}
  [data-testid="stAppViewContainer"] {{
    height: 100vh !important;
    max-height: 100vh !important;
    overflow: hidden !important;
  }}
  /* Main — единственный вертикальный скролл; держим и после collapse/expand */
  [data-testid="stAppViewContainer"] > section.main,
  [data-testid="stAppViewContainer"] section[data-testid="stMain"],
  section[data-testid="stMain"],
  [data-testid="stMain"],
  section.main,
  .main {{
    height: 100vh !important;
    max-height: 100vh !important;
    min-height: 0 !important;
    overflow-x: hidden !important;
    overflow-y: auto !important;
    overscroll-behavior: contain !important;
    flex: 1 1 auto !important;
  }}
  /* —— Sidebar в потоке (не fixed) —— */
  section[data-testid="stSidebar"],
  [data-testid="stSidebar"] {{
    position: relative !important;
    top: auto !important;
    left: auto !important;
    bottom: auto !important;
    height: 100vh !important;
    max-height: 100vh !important;
    overflow-y: auto !important;
    overflow-x: hidden !important;
    z-index: 100 !important;
    flex-shrink: 0 !important;
    background: {T["sidebar"]} !important;
    border-right: 1px solid {T["sidebar_3"]} !important;
    font-family: {T["sidebar_font"]} !important;
  }}
  /* Свернутое меню Streamlit — не трогаем transform/width, только не ломаем main */
  [data-testid="stSidebar"][aria-expanded="false"] {{
    position: relative !important;
  }}
  header[data-testid="stHeader"] {{
    background: transparent !important;
  }}
  [data-testid="stSidebar"] > div {{
    background: {T["sidebar"]} !important;
  }}
  [data-testid="stSidebar"] [data-testid="stSidebarContent"] {{
    background: {T["sidebar"]} !important;
    padding-top: 6px !important;
  }}
  [data-testid="stSidebar"] [data-testid="stSidebarNav"] {{
    padding: 6px 8px 16px !important;
    max-height: none !important;
    overflow: visible !important;
    background: {T["sidebar"]} !important;
  }}
  [data-testid="stSidebarNavViewButton"] {{ display: none !important; }}
  /* Section headers (группы меню) */
  [data-testid="stSidebar"] header[data-testid="stNavSectionHeader"],
  header[data-testid="stNavSectionHeader"] {{
    cursor: pointer !important;
    user-select: none !important;
    color: {T["sidebar_muted"]} !important;
    font-family: {T["sidebar_font"]} !important;
    font-size: {T["sidebar_section_size"]} !important;
    font-weight: 650 !important;
    letter-spacing: 0.04em !important;
    text-transform: uppercase !important;
    padding: 14px {T["sidebar_item_pad_x"]} 6px !important;
    margin: 4px 0 2px !important;
    border-top: 1px solid {T["sidebar_divider"]} !important;
    background: transparent !important;
  }}
  [data-testid="stSidebar"] header[data-testid="stNavSectionHeader"]:first-of-type {{
    border-top: 0 !important;
    padding-top: 8px !important;
  }}
  [data-testid="stSidebar"] header[data-testid="stNavSectionHeader"] span,
  [data-testid="stSidebar"] header[data-testid="stNavSectionHeader"] p {{
    color: {T["sidebar_muted"]} !important;
    font-size: {T["sidebar_section_size"]} !important;
  }}
  /* Nav links */
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {{
    min-height: {T["sidebar_item_h"]} !important;
    height: auto !important;
    padding: 6px {T["sidebar_item_pad_x"]} !important;
    margin: 1px 2px !important;
    border-radius: {T["sidebar_item_radius"]} !important;
    color: {T["sidebar_text"]} !important;
    font-family: {T["sidebar_font"]} !important;
    font-size: {T["sidebar_font_size"]} !important;
    font-weight: 500 !important;
    line-height: 1.25 !important;
    gap: 8px !important;
    border: 0 !important;
    background: transparent !important;
    transition: background 0.12s ease, color 0.12s ease !important;
  }}
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"] span {{
    color: inherit !important;
    font-size: inherit !important;
  }}
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {{
    background: {T["sidebar_hover"]} !important;
    color: #ffffff !important;
  }}
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"],
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-selected="true"] {{
    background: rgba(61, 139, 244, 0.18) !important;
    color: #ffffff !important;
    font-weight: 650 !important;
    box-shadow: inset 3px 0 0 {T["sidebar_active"]} !important;
  }}
  /* Icons in nav */
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"] svg {{
    width: 16px !important;
    height: 16px !important;
    color: {T["sidebar_muted"]} !important;
  }}
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover svg,
  [data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] svg {{
    color: #ffffff !important;
  }}
  /* Sidebar captions / shop footer under nav */
  [data-testid="stSidebar"] [data-testid="stCaption"],
  [data-testid="stSidebar"] .stMarkdown p,
  [data-testid="stSidebar"] .stMarkdown {{
    color: {T["sidebar_muted"]} !important;
    font-family: {T["sidebar_font"]} !important;
    font-size: 12px !important;
  }}
  [data-testid="stSidebar"] hr {{
    border-color: {T["sidebar_divider"]} !important;
    margin: 10px 8px !important;
  }}
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong {{
    color: {T["sidebar_text"]} !important;
    font-weight: 650 !important;
  }}

  /* Контент внутри main растёт; скролл остаётся на section[data-testid=stMain] */
  [data-testid="stMain"] .block-container {{
    padding-bottom: 6rem !important;
    overflow: visible !important;
    max-height: none !important;
  }}
  .ch-card {{
    min-height: 0 !important;
  }}
  .ch-card-body {{
    overflow: visible !important;
    display: -webkit-box;
    -webkit-line-clamp: 5;
    -webkit-box-orient: vertical;
  }}
  .hero {{
    background: var(--ai-white);
    color: var(--ai-ink);
    border: 1px solid var(--ai-border);
    border-radius: 4px;
    padding: 18px 20px;
    margin-bottom: 16px;
  }}
  .hero h1 {{
    color: var(--ai-ink); font-size: 1.55rem; margin: 0; padding: 0; font-weight: 700;
    letter-spacing: -0.02em;
  }}
  .hero p {{ color: var(--ai-muted); margin: 8px 0 0; font-size: 0.95rem; line-height: 1.45; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 4px 0 16px; }}
  .kpi {{
    background: var(--ai-white); border: 1px solid var(--ai-border); border-radius: 4px;
    padding: 12px 14px 12px 16px; position: relative; overflow: hidden; color: var(--ai-ink);
  }}
  .kpi:before {{ content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: var(--accent, var(--ai-accent)); }}
  .kpi .label {{ font-size: .72rem; text-transform: uppercase; letter-spacing: .05em; color: var(--ai-muted); font-weight: 650; }}
  .kpi .value {{ font-size: 1.45rem; font-weight: 750; margin-top: 4px; line-height: 1.15; }}
  .kpi .sub {{ font-size: .8rem; color: var(--ai-muted); margin-top: 4px; }}
  .badge {{ display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: .78rem; font-weight: 650; }}
  .panel {{
    background: var(--ai-white); border: 1px solid var(--ai-border); border-radius: 4px;
    padding: 14px 16px; color: var(--ai-ink); margin-bottom: 12px;
  }}
  .settings-grid {{
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px;
    margin: 12px 0 28px; align-items: stretch;
  }}
  @media (max-width: 1200px) {{
    .settings-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 700px) {{
    .settings-grid {{ grid-template-columns: 1fr; }}
  }}
  .settings-hub-spacer {{ min-height: 1px; width: 100%; pointer-events: none; visibility: hidden; }}
  /* Equal 4-col hub: columns that contain the marker stay 25% even if siblings are empty */
  div[data-testid="stHorizontalBlock"]:has(.settings-hub-marker) > div[data-testid="stColumn"] {{
    flex: 1 1 0 !important; min-width: 0 !important; max-width: 25% !important;
  }}
  .settings-card {{
    background: var(--ai-white); border: 1px solid var(--ai-border); border-radius: 6px; padding: 0; overflow: hidden;
    box-shadow: 0 1px 2px rgba(34,34,34,0.04); height: 100%; display: flex; flex-direction: column;
  }}
  .settings-card-hub {{ margin-bottom: 0; }}
  .settings-card .head {{
    display: flex; align-items: center; gap: 10px; padding: 14px 16px; border-bottom: 1px solid {T["border_soft"]};
    font-weight: 700; font-size: 0.98rem; color: var(--ai-ink); background: #fff; min-height: 52px;
  }}
  .settings-card .head .ico {{ font-size: 1.2rem; flex-shrink: 0; }}
  .settings-card .blurb {{
    padding: 10px 16px; color: {T["ink_muted"]}; font-size: 0.82rem; line-height: 1.4;
    border-bottom: 1px solid {T["border_soft"]}; background: #fafafa;
  }}
  .settings-card-body {{ padding: 0; background: #fff; flex: 1; }}
  .settings-card .item {{
    display: block; padding: 10px 16px; border-bottom: 1px solid {T["border_soft"]}; color: var(--ai-ink);
    font-size: 0.9rem; line-height: 1.35;
  }}
  .settings-card .item:last-child {{ border-bottom: 0; }}
  .settings-card .item.muted {{ color: {T["ink_soft"]}; }}
  .settings-section {{
    background: var(--ai-white); border: 1px solid var(--ai-border); border-radius: 6px;
    padding: 18px 20px 12px; margin: 0 0 22px; box-shadow: 0 1px 2px rgba(34,34,34,0.03);
  }}
  .settings-section-title {{
    margin: 0 0 4px; font-size: 1.15rem; font-weight: 700; color: var(--ai-ink);
    display: flex; align-items: center; gap: 8px;
  }}
  .settings-section-blurb {{
    margin: 0 0 14px; color: {T["ink_muted"]}; font-size: 0.88rem; line-height: 1.45;
  }}
  .settings-subhead {{
    margin: 16px 0 8px; padding-top: 12px; border-top: 1px solid {T["border_soft"]};
    font-size: 0.95rem; font-weight: 650; color: var(--ai-ink);
  }}
  .settings-subhead:first-of-type {{ margin-top: 4px; padding-top: 0; border-top: 0; }}
  .settings-crumb {{ margin: 0 0 8px; font-size: 0.9rem; }}
  .settings-crumb a {{ color: {T["accent"]}; text-decoration: none; }}
  .settings-check {{
    display: flex; gap: 10px; align-items: flex-start; padding: 10px 0;
    border-bottom: 1px solid {T["border_soft"]};
  }}
  .settings-check:last-child {{ border-bottom: 0; }}
  .settings-check .t {{ font-weight: 600; color: var(--ai-ink); font-size: 0.95rem; }}
  .settings-check .d {{ color: {T["ink_muted"]}; font-size: 0.84rem; margin-top: 2px; line-height: 1.4; }}
  div[data-testid="stPageLink"] a {{
    display: block !important; padding: 6px 4px !important; border-radius: 4px;
    color: var(--ai-ink) !important; font-size: 0.92rem !important;
  }}
  div[data-testid="stPageLink"] a:hover {{ background: {T["bg_info"]}; }}
  /* Settings hub list buttons: left-aligned like InSales links */
  [data-testid="stMain"] [data-testid="stButton"] > button[kind="secondary"] {{
    justify-content: flex-start !important; text-align: left !important;
    font-weight: 700 !important;
  }}
  [data-testid="stMain"] [data-testid="stButton"] > button[kind="secondary"]:hover {{
    background: {T["bg_info"]} !important;
  }}
  /* Keep form widgets inside settings sections from feeling cramped */
  .settings-section div[data-testid="stVerticalBlockBorderWrapper"] {{ margin-bottom: 0; }}
  .settings-section [data-testid="stExpander"] {{
    border: 1px solid {T["border_soft"]}; border-radius: 4px; margin-bottom: 8px;
  }}
  .promo-card {{
    display: flex; gap: 16px; align-items: stretch; background: var(--ai-white);
    border: 1px solid var(--ai-border); border-radius: 4px; overflow: hidden; margin-bottom: 14px;
  }}
  .promo-card .body {{ flex: 1; padding: 18px 20px; }}
  .promo-card .body h3 {{ margin: 0 0 6px; font-size: 1.15rem; color: var(--ai-ink); }}
  .promo-card .body p {{ margin: 0 0 10px; color: var(--ai-muted); font-size: 0.92rem; }}
  .promo-card .art {{
    width: 180px; min-height: 120px; background: var(--art, var(--ai-sidebar)); color: #fff;
    display: flex; align-items: center; justify-content: center; font-size: 2.4rem; font-weight: 800;
  }}
  .useful-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 8px; }}
  .useful-card {{
    background: var(--ai-white); border: 1px solid var(--ai-border); border-radius: 4px; padding: 14px 16px; color: var(--ai-ink);
  }}
  .useful-card .emoji {{ font-size: 1.5rem; }}
  .useful-card h4 {{ margin: 8px 0 4px; font-size: 0.98rem; }}
  .useful-card p {{ margin: 0; color: var(--ai-muted); font-size: 0.86rem; }}
  .channel-hero-card {{
    display: flex; gap: 0; border: 1px solid var(--ai-border); border-radius: 4px; overflow: hidden;
    background: var(--ai-white); margin-bottom: 8px; min-height: 110px;
  }}
  .channel-hero-art {{
    width: 96px; background: var(--art, var(--ai-accent)); color: #fff;
    display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 1.35rem;
  }}
  .channel-hero-body {{ padding: 14px 16px; flex: 1; }}
  .channel-hero-title {{ font-weight: 700; color: var(--ai-ink); margin-bottom: 4px; }}
  .channel-hero-text {{ color: var(--ai-muted); font-size: 0.88rem; line-height: 1.4; }}
  .channel-landing {{
    display: flex; gap: 20px; align-items: stretch; border: 1px solid var(--ai-border);
    border-radius: 4px; overflow: hidden; background: var(--ai-white); margin-bottom: 16px;
  }}
  .channel-landing-art {{
    width: 220px; min-height: 160px; background: var(--art, var(--ai-accent)); color: #fff;
    display: flex; align-items: center; justify-content: center; font-size: 3rem; font-weight: 800;
  }}
  .channel-landing-copy {{ padding: 22px 24px; flex: 1; }}
  .channel-landing-copy h1 {{ margin: 0 0 8px; font-size: 1.7rem; color: var(--ai-ink); }}
  .channel-landing-copy p {{ margin: 0; color: var(--ai-muted); font-size: 1rem; }}
  .alert-row {{ display: flex; gap: 10px; align-items: center; padding: 8px 0; border-bottom: 1px dashed var(--ai-border); }}
  .alert-row:last-child {{ border-bottom: 0; }}
  .verdict {{ border-radius: 4px; padding: 14px 18px; margin: 4px 0 14px; font-size: 1.02rem; border: 2px solid; }}
  .verdict b {{ font-size: 1.4rem; }}
  .src-card {{ border: 1px solid var(--ai-border); border-radius: 4px; padding: 12px 14px; background: var(--ai-white); color: var(--ai-ink); height: 100%; }}
  .src-card .name {{ font-weight: 700; }}
  .src-card .state {{ margin-top: 6px; font-size: 0.92rem; }}
  .hint {{ color: var(--ai-muted); font-size: 0.88rem; }}
  .channel-pill {{
    display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px;
    background: var(--ai-info); border: 1px solid var(--ai-border); font-size: 0.85rem; margin: 0 6px 6px 0; color: var(--ai-ink);
  }}
  div[data-testid="stMetric"] {{
    background: var(--ai-white); border: 1px solid var(--ai-border); border-radius: 4px; padding: 10px 14px;
  }}
  div[data-testid="stButton"] button[kind="primary"] {{
    background-color: var(--ai-accent) !important; border-color: var(--ai-accent) !important;
  }}
  header[data-testid="stNavSectionHeader"] {{
    cursor: pointer !important;
  }}
  [data-testid="stSidebarNav"] a {{
    pointer-events: auto !important;
  }}
  .ch-card {{
    border: 1px solid var(--ai-border); border-radius: 10px; overflow: hidden;
    background: var(--ai-white); margin-bottom: 14px;
    box-shadow: 0 1px 2px rgba(16,24,40,0.04);
  }}
  .ch-card-top {{
    display: flex; align-items: center; gap: 14px; padding: 14px 16px;
    border-bottom: 1px solid {T["border_soft"]};
  }}
  .ch-card-logo {{
    width: 48px; height: 48px; border-radius: 10px; object-fit: contain;
    background: #fff; border: 1px solid var(--ai-border); padding: 4px;
  }}
  .ch-card-title {{ font-weight: 750; font-size: 1.05rem; color: var(--ai-ink); margin: 0; }}
  .ch-card-body {{ padding: 12px 16px 14px; color: var(--ai-muted); font-size: 0.9rem; line-height: 1.45; }}
  .ch-hero {{
    display: flex; align-items: center; gap: 16px; background: var(--ai-white);
    border: 1px solid var(--ai-border); border-radius: 10px; padding: 16px 18px; margin-bottom: 16px;
  }}
  .ch-hero img {{
    width: 64px; height: 64px; border-radius: 12px; object-fit: contain;
    border: 1px solid var(--ai-border); background: #fff; padding: 4px;
  }}
  .ch-hero h1 {{ margin: 0; font-size: 1.55rem; color: var(--ai-ink); }}
  .ch-hero p {{ margin: 6px 0 0; color: var(--ai-muted); font-size: 0.95rem; }}
  /* Home dashboard — InSales-style channel / metric tiles */
  .home-ch-grid {{
    display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 10px; margin: 8px 0 4px;
  }}
  .home-ch-card {{
    background: var(--ai-white); border: 1px solid var(--ai-border); border-radius: 8px;
    padding: 12px 12px 10px; min-height: 88px; display: flex; flex-direction: column; gap: 6px;
    box-shadow: 0 1px 2px rgba(16,24,40,0.04);
  }}
  .home-ch-card .ch-name {{ font-weight: 700; font-size: 0.88rem; color: var(--ai-ink); line-height: 1.2; }}
  .home-ch-card .ch-state {{ font-size: 0.78rem; font-weight: 650; }}
  .home-ch-card .ch-detail {{ font-size: 0.72rem; color: var(--ai-muted); line-height: 1.35; margin-top: auto; }}
  .home-ch-card .ch-dot {{
    width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 6px; vertical-align: 1px;
  }}
</style>
"""


NO_TRANSLATE_JS = """<script>
/* Do not monkey-patch Node.prototype — it breaks Streamlit sidebar clicks. */
const root = document.documentElement;
root.lang = "ru";
root.setAttribute("translate", "no");
root.classList.add("notranslate");
if (!document.querySelector('meta[name="google"]')) {
  const m = document.createElement("meta");
  m.name = "google";
  m.content = "notranslate";
  document.head.appendChild(m);
}
/* Sidebar «Настройки» while nested (?sv=) → hard-nav to hub. */
if (!window.__aiSettingsHubNav) {
  window.__aiSettingsHubNav = true;
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest ? e.target.closest("a") : null;
    if (!a) return;
    var href = a.getAttribute("href") || "";
    var path = "";
    try { path = new URL(href, location.origin).pathname.replace(/\\/+$/, ""); }
    catch (err) { path = String(href).split("?")[0].replace(/\\/+$/, ""); }
    if (path !== "/settings") return;
    if (!/[?&]sv=/.test(location.search || "")) return;
    e.preventDefault();
    e.stopPropagation();
    location.assign("/settings");
  }, true);
}
</script>"""

# После collapse/expand Streamlit иногда сбрасывает overflow у main — возвращаем скролл.
SIDEBAR_SCROLL_FIX_JS = """<script>
(function () {
  if (window.__aiMainScrollFix) return;
  window.__aiMainScrollFix = true;
  function fixMainScroll() {
    var mains = document.querySelectorAll('[data-testid="stMain"], section.main');
    for (var i = 0; i < mains.length; i++) {
      var el = mains[i];
      el.style.setProperty("overflow-y", "auto", "important");
      el.style.setProperty("overflow-x", "hidden", "important");
      el.style.setProperty("height", "100vh", "important");
      el.style.setProperty("max-height", "100vh", "important");
      el.style.setProperty("min-height", "0", "important");
    }
    var app = document.querySelector('[data-testid="stAppViewContainer"]');
    if (app) {
      app.style.setProperty("overflow", "hidden", "important");
      app.style.setProperty("height", "100vh", "important");
    }
  }
  fixMainScroll();
  var obs = new MutationObserver(function () { fixMainScroll(); });
  obs.observe(document.body, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["aria-expanded", "class", "style"]
  });
  document.addEventListener("click", function (e) {
    var t = e.target && e.target.closest
      ? e.target.closest('[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"], button')
      : null;
    if (!t) return;
    setTimeout(fixMainScroll, 0);
    setTimeout(fixMainScroll, 50);
    setTimeout(fixMainScroll, 200);
  }, true);
})();
</script>"""


def inject_css() -> None:
    st.html(NO_TRANSLATE_JS, unsafe_allow_javascript=True)
    st.html(SIDEBAR_SCROLL_FIX_JS, unsafe_allow_javascript=True)
    st.markdown(CSS, unsafe_allow_html=True)
    try:
        from analitik_importa.ui.channel_brands import sidebar_logo_css, sidebar_section_logo_js

        logo_css = sidebar_logo_css()
        if logo_css:
            st.markdown(f"<style>{logo_css}</style>", unsafe_allow_html=True)
        section_js = sidebar_section_logo_js()
        if section_js:
            st.html(section_js, unsafe_allow_javascript=True)
    except Exception:
        pass


def settings() -> Settings:
    from analitik_importa.cabinet_settings import settings_for_tenant
    from analitik_importa.tenant import current_tenant_id

    return settings_for_tenant(book(), current_tenant_id())


def cabinet_env_writes_allowed() -> bool:
    """Запись в общий `.env` — только legacy CLI-контур, не кабинет арендатора."""
    from analitik_importa.config import get_settings
    from analitik_importa.shop_credentials import env_seller_keys_allowed
    from analitik_importa.tenant import current_tenant_id

    return env_seller_keys_allowed(current_tenant_id(), saas_mode=get_settings().saas_mode)


def refuse_cabinet_env_write() -> bool:
    """True если запись запрещена (ошибка уже показана)."""
    if cabinet_env_writes_allowed():
        return False
    st.error(
        "В кабинете аккаунта ключи и параметры не пишутся в общий `.env`. "
        "Сохраните API магазина в «Регистрация магазинов»."
    )
    return True


def persist_cabinet_settings(values: dict[str, object]) -> str:
    """Сохранить параметры кабинета: `.env` только в legacy, иначе SQL арендатора.

    Возвращает короткое описание места хранения для toast.
    """
    from analitik_importa.env_store import update_env

    if cabinet_env_writes_allowed():
        update_env(values)
        _snapshot.clear()
        st.cache_data.clear()
        return ".env"
    try:
        book().upsert_tenant_settings(values)
    except ValueError as exc:
        st.error(str(exc))
        raise
    _snapshot.clear()
    st.cache_data.clear()
    return "аккаунт"


@st.cache_resource
def book() -> Book:
    """SQL Book (SQLite по DATABASE_URL)."""
    from analitik_importa.db import get_book

    return get_book()


def fmt_rub(value: float | None) -> str:
    """Money formatter bound to «Настройки → Валюты» (symbol, kopecks, thousands)."""
    try:
        return settings().format_money(value)
    except Exception:
        if value is None or (isinstance(value, float) and (math.isinf(value) or math.isnan(value))):
            return "—"
        return f"{value:,.0f} ₽".replace(",", " ")


def fmt_num(value: float | None, digits: int = 0) -> str:
    if value is None or (isinstance(value, float) and (math.isinf(value) or math.isnan(value))):
        return "—"
    return f"{value:,.{digits}f}".replace(",", " ")


def fmt_pct(value: float | None, digits: int = 1) -> str:
    if value is None or (isinstance(value, float) and (math.isinf(value) or math.isnan(value))):
        return "—"
    return f"{value:.{digits}f} %"


def hero(title: str, subtitle: str = "") -> None:
    st.markdown(
        f'<div class="hero"><h1>{html.escape(title)}</h1>'
        + (f"<p>{html.escape(subtitle)}</p>" if subtitle else "")
        + "</div>",
        unsafe_allow_html=True,
    )


def page_hero(emoji: str, title: str, subtitle: str = "", *, logo_key: str | None = None) -> None:
    if logo_key:
        try:
            from analitik_importa.ui.channel_brands import logo_data_uri

            uri = logo_data_uri(logo_key)
        except Exception:
            uri = None
        if uri:
            st.markdown(
                f'<div class="ch-hero"><img src="{uri}" alt="{html.escape(title)}"/>'
                f"<div><h1>{html.escape(title)}</h1>"
                + (f"<p>{html.escape(subtitle)}</p>" if subtitle else "")
                + "</div></div>",
                unsafe_allow_html=True,
            )
            return
    hero(f"{emoji} {title}", subtitle)


@dataclass
class Kpi:
    label: str
    value: str
    sub: str = ""
    accent: str = T["accent"]


def kpi_row(items: list[Kpi]) -> None:
    cards = "".join(
        f'<div class="kpi" style="--accent:{k.accent}"><div class="label">{html.escape(k.label)}</div>'
        f'<div class="value">{html.escape(k.value)}</div>'
        + (f'<div class="sub">{html.escape(k.sub)}</div>' if k.sub else "")
        + "</div>"
        for k in items
    )
    st.markdown(f'<div class="kpis">{cards}</div>', unsafe_allow_html=True)


def badge(text: str, color: str) -> str:
    return f'<span class="badge" style="background:{color}1f;color:{color}">{html.escape(text)}</span>'


def status_badge(status: str) -> str:
    return badge(status, STATUS_COLOR.get(status, "#64748b"))


def verdict_banner(verdict: Verdict, title: str, detail: str = "") -> None:
    st.markdown(
        f'<div class="verdict" style="background:{VERDICT_BG[verdict]};'
        f'border-color:{VERDICT_COLOR[verdict]};color:{VERDICT_COLOR[verdict]}">'
        f"{title}: <b>{VERDICT_RU[verdict]}</b>"
        f"{'<br/>' + detail if detail else ''}</div>",
        unsafe_allow_html=True,
    )


def settings_card(title: str, emoji: str, items: list[tuple[str, str, bool]]) -> str:
    rows = []
    for label, _key, muted in items:
        cls = "item muted" if muted else "item"
        rows.append(f'<div class="{cls}">{html.escape(label)}</div>')
    return (
        f'<div class="settings-card"><div class="head"><span class="ico">{emoji}</span>'
        f"{html.escape(title)}</div>{''.join(rows)}</div>"
    )


def settings_card_grid(cards_html: list[str]) -> None:
    st.markdown(f'<div class="settings-grid">{"".join(cards_html)}</div>', unsafe_allow_html=True)


def promo_card(title: str, text: str, art: str, art_bg: str = T["sidebar"]) -> None:
    st.markdown(
        f'<div class="promo-card"><div class="body"><h3>{html.escape(title)}</h3>'
        f"<p>{html.escape(text)}</p></div>"
        f'<div class="art" style="--art:{art_bg}">{html.escape(art)}</div></div>',
        unsafe_allow_html=True,
    )


def useful_cards(items: list[tuple[str, str, str]]) -> None:
    cards = "".join(
        f'<div class="useful-card"><div class="emoji">{html.escape(e)}</div>'
        f"<h4>{html.escape(t)}</h4><p>{html.escape(d)}</p></div>"
        for e, t, d in items
    )
    st.markdown(f'<div class="useful-grid">{cards}</div>', unsafe_allow_html=True)


def demo_toggle(key: str = "analytics_demo") -> bool:
    tabs = st.radio(
        "Источник данных",
        ["Мои данные", "Демо"],
        horizontal=True,
        key=key,
        label_visibility="collapsed",
    )
    return tabs == "Демо"


def period_compare_bar(key: str) -> tuple[date, date, date, date]:
    today = date.today()
    presets = {
        "Сегодня": (today, today),
        "Вчера": (today - timedelta(days=1), today - timedelta(days=1)),
        "7 дней": (today - timedelta(days=6), today),
        "30 дней": (today - timedelta(days=29), today),
        "Этот месяц": (today.replace(day=1), today),
    }
    c1, c2, c3 = st.columns([2, 2, 2])
    choice = c1.segmented_control("Период", list(presets), default="30 дней", key=f"{key}_preset") or "30 дней"
    d1, d2 = presets[choice]
    span = (d2 - d1).days + 1
    p2 = d1 - timedelta(days=1)
    p1 = p2 - timedelta(days=span - 1)
    c2.caption(f"Текущий: {d1.strftime('%d.%m')} — {d2.strftime('%d.%m.%Y')}")
    c3.caption(f"Сравнение: {p1.strftime('%d.%m')} — {p2.strftime('%d.%m.%Y')}")
    return d1, d2, p1, p2


def channel_filter(key: str) -> str:
    return st.selectbox(
        "Канал",
        ["Все", "Ozon", "Wildberries", "Яндекс.Маркет", "Мегамаркет", "Авито", "Сайт"],
        key=f"{key}_channel",
    )


@st.cache_data(ttl=600, show_spinner=False)
def _snapshot(
    ozon_id: str,
    ozon_key: str,
    wb_token: str,
    window: int,
    shops_fp: str,
    tenant_id: int,
) -> MpSnapshot:
    from analitik_importa.shop_credentials import shops_fingerprint

    _ = shops_fp  # part of cache key (registered shops)
    _ = tenant_id
    return collect_snapshot(settings(), window, book=book())


def snapshot() -> MpSnapshot:
    from analitik_importa.shop_credentials import shops_fingerprint
    from analitik_importa.tenant import current_tenant_id

    s = settings()
    with st.spinner("Загружаю данные маркетплейсов…"):
        return _snapshot(
            s.ozon_client_id,
            s.ozon_api_key,
            s.wb_api_token,
            s.sales_window_days,
            shops_fingerprint(book()),
            current_tenant_id(),
        )


def refresh_button(key: str) -> None:
    if st.button("↻ Обновить данные МП", key=key, help="Данные маркетплейсов кешируются на 10 минут"):
        _snapshot.clear()
        st.rerun()


def connections_note(snap: MpSnapshot) -> None:
    parts = []
    for mp, label in (("ozon", "Ozon"), ("wb", "Wildberries"), ("ym", "Я.Маркет"), ("avito", "Авито")):
        connected = bool(snap.connected.get(mp))
        parts.append(
            badge(
                f"● {label}: {'подключён' if connected else 'не подключён'}",
                "#2f9e44" if connected else "#858a91",
            )
        )
    sources = ""
    if getattr(snap, "shop_sources", None):
        sources = f' · кабинеты: {", ".join(snap.shop_sources[:6])}'
        if len(snap.shop_sources) > 6:
            sources += "…"
    st.markdown(
        " ".join(parts)
        + f' <span class="hint">· продажи за {snap.window_days} дн. · обновлено '
        f'{snap.fetched_at.strftime("%H:%M")}{sources}</span>',
        unsafe_allow_html=True,
    )
    for err in snap.errors:
        st.warning(err)
