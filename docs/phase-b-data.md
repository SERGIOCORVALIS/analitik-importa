# Данные, наблюдаемость, витрина

Контракт. Нагрузку 1,5 млн не измеряли: данных нет.

## SQL

- Dev/test: SQLite.
- Prod/stage: `DATABASE_URL=postgresql://…`, пул psycopg, `BIGSERIAL`, `NUMERIC` для денежных колонок.
- Журнал `schema_migrations`.
- Локальный Docker Postgres публикуется на `POSTGRES_HOST_PORT` (по умолчанию 5432). Если порт занят чужим Postgres, берите 5433. Нагрузку 1,5 млн это не измеряет.

## Redis

`APP_ENV=prod|stage` не стартует без живого `REDIS_URL`. `GET /health/ready` ставит `redis: true` только при живом Redis; in-memory в dev показывается как `redis_backend: memory`.

## Auth

- Cookie `ai_session` HttpOnly, без handoff в URL кабинета.
- CSRF: `GET /api/csrf` + заголовок `X-CSRF-Token` на POST регистрации/входа/сброса.
- Сброс пароля, «выйти везде», роль `staff` вместо `SUPPORT_STAFF_KEY`.

## Оплата

ЮKassa: создание платежа при ключах, webhook на `/api/billing/webhook` перепроверяет статус через API. Без ключей paid не ставится. Stub только вне prod.

## Наблюдаемость

- `GET /metrics` Prometheus: HTTP, latency histogram, login/register/webhook, sync ok/fail. При живом Redis счётчики общие для витрины, jobs и кабинета.
- JSON-логи `request_id`, `route`, `status`, `latency_ms` без email/пароля.
- Sentry/OTEL включаются при `SENTRY_DSN` / `OTEL_EXPORTER_OTLP_ENDPOINT` и установленных пакетах.
- Compose поднимает Prometheus (`:9090`) и Grafana (`:3000`). Пароль Grafana: `GRAFANA_ADMIN_PASSWORD`.

## Docker / CI

`docker compose up -d` — Postgres, Redis, landing, Prometheus. CI: pytest + Postgres/Redis services.

## Витрина

canonical, OG, JSON-LD без рейтингов, `robots.txt`, `sitemap.xml` на `https://analitik-importa.ru/`. Контакт поддержки: `support@analitik-importa.ru`. Метрика грузится только после согласия в cookie-баннере.

Живые кабинеты на витрине: Ozon, WB, Яндекс Маркет, Avito, сайт. Мегамаркет — ключи без единого склада. AliExpress и VK как API продавца не подключены.

First-party `POST /api/event` (pageview/CTA, без email). На `users` пишутся UTM first-touch (один раз) и last-touch (обновляется при новой метке). Шрифты витрины лежат локально в `landing/fonts/`, без Google Fonts.

## Тариф и фон

Лимит магазинов: trial/starter 3, pro 15, business без лимита. Счётчик «подключено» на главной считает только `live`. Seller-ключи из `.env` не подмешиваются кабинету арендатора; сайт считается живым после записи в реестр. Налоги, валюты и карточка магазина аккаунта хранятся в `tenant_settings`. Истёкший тариф не добавляет магазины и не попадает в фоновый sync.

`analitik jobs-tick` истекает pending-платежи, чистит сессии и синхронизирует пачку арендаторов с магазинами и живым тарифом (`JOBS_SYNC_BATCH`). Sync держит lock. Полный обход всех кабинетов за тик не делается.

Реклама Ozon, бухгалтерия и диалоги VK/AliExpress читают ключи из реестра магазинов аккаунта. Главная не держит прошлый `live`, если магазина в реестре уже нет. `analitik sync --user-id` синхронизирует выбранного арендатора.

Эксплуатация: [`runbooks.md`](runbooks.md), [`threat-model.md`](threat-model.md), [`legal-checklist.md`](legal-checklist.md). Caddy: `deploy/Caddyfile`.
