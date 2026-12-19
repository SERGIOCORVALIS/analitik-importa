# Analitik Importa

Платформа селлера и импорта из Китая: сайт, Ozon, Wildberries, аналитика, реклама и закупка в одном окне.

Источники:

- **eBay Browse API** — глобальный ценовой коридор (только аналитика)
- **MPSTATS API** — Wildberries / Ozon / Яндекс Маркет (поиск ниши)
- **Amazon Creators API** — каталог / цена / рейтинг (не объём продаж в РФ)
- **Ozon / WB Seller API** — ваш магазин: товары, заказы, финансы, остатки
- **Unit economics** — локальный расчёт маржи Китай → РФ МП

Витрина (статика): http://127.0.0.1:8501 — `python scripts/landing_server.py`  
Кабинет Streamlit: http://127.0.0.1:8502 — `run_dashboard.bat`  
После «Выйти» / без сессии → витрина :8501. Кабинет лендинг не показывает.  
Хост витрины и кабинета должен совпадать: cookie `ai_session` не переносится между `localhost` и `127.0.0.1`.

Хранилище: SQL SQLite (`DATABASE_URL` / `data/analitik.db`) — users, shops, sessions, payments, support chat.  
Бизнес-таблицы склада изолированы по `user_id`. Ключи магазинов шифруются (`CREDENTIALS_ENCRYPTION_KEY`).  
Кэш/сессии/rate-limit: Redis (`REDIS_URL`), без URL — in-memory в процессе.  
Контракт фазы A: [`docs/phase-a-security.md`](docs/phase-a-security.md).  
Данные, Postgres, Redis, метрики, SEO: [`docs/phase-b-data.md`](docs/phase-b-data.md).  
Runbooks / threat model / legal: [`docs/runbooks.md`](docs/runbooks.md).

## Setup

```powershell
cd c:\Users\dolma\Documents\ANALITIK-IMPORTA
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
copy .env.example .env
```

| Ключи | Где взять |
|-------|-----------|
| `EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET` | https://developer.ebay.com |
| `MPSTATS_TOKEN` | https://mpstats.io/userpanel |
| `OZON_CLIENT_ID`, `OZON_API_KEY` | seller.ozon.ru → Настройки → Seller API |
| `OZON_PERF_CLIENT_ID`, `OZON_PERF_CLIENT_SECRET` | seller.ozon.ru → Продвижение → Performance API |
| `WB_API_TOKEN` | seller.wildberries.ru → Доступ к API |
| `AMAZON_CREDENTIAL_ID`, `AMAZON_CREDENTIAL_SECRET`, `AMAZON_PARTNER_TAG` | Amazon Associates → Creators API |

## CLI

```powershell
.\.venv\Scripts\analitik --help
.\.venv\Scripts\analitik econ --cost-cny 25 --sell-rub 2990 --mp wb
.\.venv\Scripts\analitik analyze "powerbank" --wb-path "..." --ozon-path "..." --cost-cny 25 --sell-rub 2990 --mp wb
.\.venv\Scripts\analitik scan --open
.\.venv\Scripts\analitik jobs-tick
```

Отчёты: `reports/*.html`, `*.xml`, `*.md`, `*.json`.

## Дашборд

Витрина: `python scripts/landing_server.py` → http://127.0.0.1:8501  
Кабинет: [`run_dashboard.bat`](run_dashboard.bat) → http://127.0.0.1:8502

| Группа | Страницы |
|---|---|
| Главная | задачи, остатки, ниши, блок «Полезное» |
| Заказы | единая лента, отгрузки, задачи |
| Товары | каталог, импорт/экспорт, цены и остатки, выгрузки, закупки, движения |
| Доставка | схемы FBO / FBS / DBS |
| Аналитика | сводка, товарка ABC/₽₽₽/XYZ, П&У, продажи, оборачиваемость, реклама, источники, дефицит, расходы, поиск ниши, бухгалтерия |
| Продвижение | Ozon / WB / VK / Директ, реклама Ozon, брошенные корзины |
| Клиенты | покупатели сайта, правила скидок |
| Диалоги | отзывы, вопросы, шаблоны ответов |
| Каналы | сайт, Ozon, WB (+ заготовки YM / Мегамаркет / Ali / VK) |
| Закупка из Китая | автопоиск, план, анализ ниши, юнит-экономика |
| Система | история отчётов, настройки (карточки + `.env`) |

Данные склада и заказов сайта: `data/analitik.db`.

## Автопоиск без API

[`run_autoscan.bat`](run_autoscan.bat) — ниши из `catalog.py`, Яндекс Маркет + Amazon public search.

## Tests

```powershell
.\.venv\Scripts\pytest -q
```

## Лицензия / License

Единственный и исключительный правообладатель: Панков Сергей Владимирович (Sergey Vladimirovich Pankov). Код проприетарный; любые действия с ним — только с предварительного письменного согласия. См. [LICENSE](LICENSE) и [NOTICE](NOTICE).

Sole and exclusive copyright holder: Панков Сергей Владимирович (Sergey Vladimirovich Pankov). Proprietary code; any action requires prior written consent. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
