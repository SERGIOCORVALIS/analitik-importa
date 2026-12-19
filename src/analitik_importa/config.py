from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Temporary demo mode for eBay / MPSTATS / Amazon until live keys are ready.
    use_api_stubs: bool = False

    ebay_client_id: str = ""
    ebay_client_secret: str = ""
    ebay_marketplace_id: str = "EBAY_US"

    mpstats_token: str = ""

    ozon_client_id: str = ""
    ozon_api_key: str = ""

    # Ozon Performance API (реклама): seller.ozon.ru → Продвижение → Performance API → сервисный аккаунт.
    ozon_perf_client_id: str = ""
    ozon_perf_client_secret: str = ""

    wb_api_token: str = ""

    # Yandex Market Partner API
    ym_campaign_id: str = ""
    ym_api_token: str = ""

    # SberMegaMarket / Мегамаркет merchant token
    megamarket_token: str = ""

    # Avito API (client credentials)
    avito_client_id: str = ""
    avito_client_secret: str = ""

    # VK community (messages + market reviews)
    vk_community_token: str = ""
    vk_group_id: str = ""

    # AliExpress Open Platform (TOP)
    aliexpress_app_key: str = ""
    aliexpress_app_secret: str = ""
    aliexpress_access_token: str = ""

    amazon_credential_id: str = ""
    amazon_credential_secret: str = ""
    amazon_partner_tag: str = ""
    amazon_marketplace: str = "www.amazon.com"

    # Optional browser Cookie after solving captcha once (DevTools → Application → Cookie).
    yandex_market_cookie: str = ""
    amazon_cookie: str = ""

    cny_rub_rate: float = Field(default=12.5, gt=0)
    cargo_per_kg_rub: float = Field(default=450.0, ge=0)
    default_weight_kg: float = Field(default=0.3, gt=0)
    commission_wb_pct: float = Field(default=15.0, ge=0)
    commission_ozon_pct: float = Field(default=15.0, ge=0)
    commission_ym_pct: float = Field(default=12.0, ge=0)
    commission_avito_pct: float = Field(default=5.0, ge=0)
    ads_pct: float = Field(default=8.0, ge=0)
    defect_pct: float = Field(default=3.0, ge=0)
    target_margin_pct: float = Field(default=25.0, ge=0)

    # Stock planning defaults (per product they can be overridden in the catalog).
    lead_time_days: int = Field(default=45, ge=1)
    safety_days: int = Field(default=14, ge=0)
    cover_days: int = Field(default=60, ge=1)
    sales_window_days: int = Field(default=30, ge=7, le=90)

    # Accounting: usn6 | usn15 | npd | osno | none
    tax_mode: str = "usn6"
    tax_rate_pct: float = Field(default=6.0, ge=0)

    # --- InSales-like store card / taxes / currencies (cabinet settings) ---
    shop_name: str = "Analitik Importa"
    # SQL: sqlite:///… (dev/test) или postgresql://… (prod/stage).
    database_url: str = Field(default="", validation_alias=AliasChoices("DATABASE_URL", "database_url"))
    # Redis: redis://localhost:6379/0 — сессии, кэш автопоиска, rate limit. Пусто → memory.
    redis_url: str = Field(default="", validation_alias=AliasChoices("REDIS_URL", "redis_url"))
    # dev | test | stage | prod. Prod: rate-limit fail-closed, HSTS.
    app_env: str = Field(default="dev", validation_alias=AliasChoices("APP_ENV", "ANALITIK_ENV", "app_env"))
    # true: SaaS — запрет копирования ключей магазинов в общий .env
    saas_mode: bool = Field(default=False, validation_alias=AliasChoices("SAAS_MODE", "saas_mode"))
    # Сколько арендаторов с магазинами синхронизировать за один jobs-tick. Не полный обход базы.
    jobs_sync_batch: int = Field(
        default=5,
        ge=0,
        le=100,
        validation_alias=AliasChoices("JOBS_SYNC_BATCH", "jobs_sync_batch"),
    )
    landing_cors_origins: str = Field(
        default="",
        validation_alias=AliasChoices("LANDING_CORS_ORIGINS", "landing_cors_origins"),
    )
    # Публичная витрина (статика :8501). Env: PUBLIC_LANDING_URL. Пусто → http://127.0.0.1:8501/
    public_landing_url: str = Field(default="", validation_alias=AliasChoices("PUBLIC_LANDING_URL", "public_landing_url"))
    # Кабинет Streamlit (:8502). Env: LANDING_DASHBOARD_URL (предпочтительно) или DASHBOARD_URL
    dashboard_url: str = Field(
        default="",
        validation_alias=AliasChoices(
            "LANDING_DASHBOARD_URL",
            "DASHBOARD_URL",
            "landing_dashboard_url",
            "dashboard_url",
        ),
    )
    # Почта сотрудника (чат «Помощь» + контакты на витрине). Env: SUPPORT_EMAIL
    support_email: str = Field(default="", validation_alias=AliasChoices("SUPPORT_EMAIL", "support_email"))
    # Секрет для ответа сотрудника в чате помощи (не публиковать)
    support_staff_key: str = Field(default="", validation_alias=AliasChoices("SUPPORT_STAFF_KEY", "support_staff_key"))
    shop_phone: str = ""
    shop_email: str = ""
    shop_sender_name: str = "Интернет-магазин"
    shop_notify_email: str = ""
    shop_org_name: str = ""
    shop_country: str = "Россия"
    shop_region: str = ""
    shop_city: str = ""
    shop_timezone: str = "Europe/Moscow"
    shop_next_order: int = Field(default=1, ge=1)
    shop_captcha: str = "yandex"  # google | yandex
    shop_reserve_on: str = "create"  # create | agree | ship
    shop_hide_zero_stock: bool = False
    shop_move_zero_end: bool = False
    shop_auto_stock: bool = True
    shop_forbid_overorder: bool = True
    shop_allow_reserve_short: bool = False
    shop_order_line_comments: bool = False
    shop_phone_source: bool = False
    shop_kit_real_stock: bool = False
    shop_kit_sum_warehouses: bool = False
    shop_zero_paid: bool = False
    shop_fbs_notify: bool = True

    # VAT (visual / default for products) — none | 0 | 10 | 20
    vat_default: str = "none"
    vat_excise_subject: bool = False
    vat_skip_delivery: bool = False

    # Site + warehouse currencies
    currency_site: str = "RUB"
    currency_symbol: str = "₽"
    currency_hide_kopecks: bool = True
    currency_split_thousands: bool = True
    currency_round_discounts: bool = False
    currency_warehouse: str = "RUB"
    currency_use_cbr: bool = False
    currency_markup_pct: float = Field(default=0.0, ge=0)
    currency_round_whole: bool = False

    # --- Import / monitoring / alerts (Analitik Importa) ---
    monitor_amazon: bool = True
    monitor_ebay: bool = True
    monitor_mpstats: bool = True
    monitor_yandex_market: bool = True
    alert_stock_days: int = Field(default=14, ge=1, le=365)
    alert_margin_pct: float = Field(default=15.0, ge=0)
    alert_price_drop_pct: float = Field(default=10.0, ge=0)
    china_lead_remind: bool = True
    china_include_cargo: bool = True

    def effective_cny_rub_rate(self) -> float:
        """Warehouse CNY→RUB rate with optional markup from «Валюты»."""
        return float(self.cny_rub_rate) * (1.0 + float(self.currency_markup_pct) / 100.0)

    def effective_cargo_per_kg_rub(self) -> float:
        """Cargo ₽/kg used in unit econ; 0 when «учитывать карго» выключено."""
        if not self.china_include_cargo:
            return 0.0
        return float(self.cargo_per_kg_rub)

    def vat_pct(self) -> float | None:
        """Default VAT % for display/estimates, or None if «Без НДС»."""
        raw = (self.vat_default or "none").strip().lower()
        if raw in ("", "none", "без ндс", "-1"):
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    def vat_label(self) -> str:
        pct = self.vat_pct()
        if pct is None:
            return "Без НДС"
        if self.vat_excise_subject:
            return f"НДС {pct:g}% · акцизный предмет расчёта"
        return f"НДС {pct:g}%"

    def format_money(self, value: float | None) -> str:
        """Format amount using site currency settings (symbol, kopecks, thousands)."""
        import math

        if value is None or (isinstance(value, float) and (math.isinf(value) or math.isnan(value))):
            return "—"
        amount = float(value)
        if self.currency_round_whole:
            amount = round(amount)
        digits = 0 if self.currency_hide_kopecks or self.currency_round_whole else 2
        if self.currency_split_thousands:
            body = f"{amount:,.{digits}f}".replace(",", " ")
        else:
            body = f"{amount:.{digits}f}"
        symbol = (self.currency_symbol or "₽").strip() or "₽"
        # Site currency code is informational when symbol already set.
        return f"{body} {symbol}".strip()

    def require_ebay(self) -> None:
        if not self.ebay_client_id.strip() or not self.ebay_client_secret.strip():
            raise RuntimeError(
                "eBay credentials missing. Set EBAY_CLIENT_ID and EBAY_CLIENT_SECRET in .env "
                "(see https://developer.ebay.com)."
            )

    def require_mpstats(self) -> None:
        if not self.mpstats_token.strip():
            raise RuntimeError(
                "MPSTATS_TOKEN missing. Set it in .env after activating "
                "Внешняя аналитика at https://mpstats.io/userpanel"
            )

    def require_ozon_seller(self) -> None:
        missing = [
            name
            for name, value in (
                ("OZON_CLIENT_ID", self.ozon_client_id),
                ("OZON_API_KEY", self.ozon_api_key),
            )
            if not value.strip()
        ]
        if missing:
            raise RuntimeError(
                "Ozon Seller API credentials missing: "
                + ", ".join(missing)
                + ". See seller.ozon.ru -> Настройки -> Seller API."
            )

    def require_ozon_performance(self) -> None:
        missing = [
            name
            for name, value in (
                ("OZON_PERF_CLIENT_ID", self.ozon_perf_client_id),
                ("OZON_PERF_CLIENT_SECRET", self.ozon_perf_client_secret),
            )
            if not value.strip()
        ]
        if missing:
            raise RuntimeError(
                "Ozon Performance API credentials missing: "
                + ", ".join(missing)
                + ". seller.ozon.ru → Продвижение → Performance API → создать сервисный аккаунт."
            )

    def require_wb_seller(self) -> None:
        if not self.wb_api_token.strip():
            raise RuntimeError(
                "WB_API_TOKEN missing. Создайте токен: seller.wildberries.ru → Настройки → Доступ к API "
                "(категории: Контент, Статистика, Аналитика, Цены и скидки; режим «Только чтение»)."
            )

    def require_ym(self) -> None:
        missing = [
            name
            for name, value in (
                ("YM_CAMPAIGN_ID", self.ym_campaign_id),
                ("YM_API_TOKEN", self.ym_api_token),
            )
            if not value.strip()
        ]
        if missing:
            raise RuntimeError(
                "Яндекс.Маркет: не хватает "
                + ", ".join(missing)
                + ". partner.market.yandex.ru → Настройки → API → Api-Key."
            )

    def require_megamarket(self) -> None:
        if not self.megamarket_token.strip():
            raise RuntimeError(
                "MEGAMARKET_TOKEN missing. Возьмите токен в partner.megamarket.ru → интеграция / API."
            )

    def require_avito(self) -> None:
        missing = [
            name
            for name, value in (
                ("AVITO_CLIENT_ID", self.avito_client_id),
                ("AVITO_CLIENT_SECRET", self.avito_client_secret),
            )
            if not value.strip()
        ]
        if missing:
            raise RuntimeError(
                "Авито: не хватает "
                + ", ".join(missing)
                + ". developers.avito.ru → приложение → Client ID / Secret."
            )

    def require_amazon(self) -> None:
        missing = [
            name
            for name, value in (
                ("AMAZON_CREDENTIAL_ID", self.amazon_credential_id),
                ("AMAZON_CREDENTIAL_SECRET", self.amazon_credential_secret),
                ("AMAZON_PARTNER_TAG", self.amazon_partner_tag),
            )
            if not value.strip()
        ]
        if missing:
            raise RuntimeError(
                "Amazon Creators API credentials missing: "
                + ", ".join(missing)
                + ". Register Associates + Creators API credentials first."
            )

    def commission_pct_for(self, marketplace: str) -> float:
        key = marketplace.strip().lower()
        mapping = {
            "wb": self.commission_wb_pct,
            "wildberries": self.commission_wb_pct,
            "ozon": self.commission_ozon_pct,
            "oz": self.commission_ozon_pct,
            "ym": self.commission_ym_pct,
            "yandex": self.commission_ym_pct,
            "yandex_market": self.commission_ym_pct,
            "avito": self.commission_avito_pct,
        }
        if key not in mapping:
            raise ValueError(f"Unknown marketplace for commission: {marketplace}")
        return mapping[key]


@lru_cache
def get_settings() -> Settings:
    return Settings()
