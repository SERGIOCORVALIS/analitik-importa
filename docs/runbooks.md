# Runbooks

Контракт эксплуатации. Нагрузку 1,5 млн пользователей здесь не измеряли.

## Старт локально

1. Скопировать `.env.example` → `.env`, задать `CREDENTIALS_ENCRYPTION_KEY`.
2. Витрина: `python scripts/landing_server.py` → `:8501`.
3. Кабинет: `run_dashboard.bat` → `:8502`.
4. Хост витрины и кабинета должен совпадать (`127.0.0.1` **или** `localhost`). На бою cookie идёт с `COOKIE_DOMAIN=.analitik-importa.ru`.

Docker (когда daemon запущен):

```powershell
docker compose up -d --build
```

Состав: Postgres, Redis, landing, dashboard, jobs, Caddy (`:8080` витрина, `:8502` кабинет через Caddy), Prometheus (`:9090`), Grafana (`:3000`).

Если на хосте уже заняты `5432` / `6379`, задайте свободные порты публикации:

```powershell
$env:POSTGRES_HOST_PORT='55432'
$env:REDIS_HOST_PORT='6379'
docker compose up -d postgres redis
```

Проверка с хоста тогда идёт на выбранный `POSTGRES_HOST_PORT`. Внутри compose сервисы ходят на `postgres:5432`.

## Домен и почта

Домен `analitik-importa.ru` зарегистрирован в REG.RU (NS `ns1.hosting.reg.ru` / `ns2.hosting.reg.ru`). Публичный контакт: `support@analitik-importa.ru`.

Сейчас A-запись указывает на виртуальный хостинг REG.RU (`server18.hosting.reg.ru`) со страницей «домен привязан к хостингу». Этот стек (Python, Streamlit, Postgres, Redis) на shared-хостинг не ставится. Чтобы открыть витрину и кабинет на домене, нужен VPS:

1. A/AAAA: `analitik-importa.ru`, `www`, `app` → IP VPS. MX оставить на `mx1.hosting.reg.ru` / `mx2.hosting.reg.ru`.
2. На VPS: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`.
3. В панели хостинга REG.RU создать ящик `support@analitik-importa.ru`. Веб-клиент: `https://webmail.hosting.reg.ru`.
4. В `.env` VPS: `SMTP_HOST=mail.hosting.reg.ru`, `SMTP_PORT=465`, `SMTP_USER`/`SMTP_FROM` = этот ящик, пароль ящика в `SMTP_PASSWORD`. Без пароля письма из кабинета не уходят.
5. Добавить TXT `_dmarc`: `v=DMARC1; p=none; rua=mailto:support@analitik-importa.ru`.

Локально витрина остаётся на `:8501`, кабинет на `:8502`. Боевые URL в локальный `.env` не подставлять, пока DNS не указывает на VPS.

## Health

- `GET /health/live` — процесс витрины жив.
- `GET /health/ready` — SQL открывается. Поле `redis` истинно только при живом Redis; `redis_backend` показывает `redis`, `memory` или `memory-fallback`. В `APP_ENV=prod|stage` без живого Redis ready = 503.
- `GET /metrics` — счётчики HTTP, latency, логина, регистрации, webhook, sync и uptime процесса.
- Grafana читает Prometheus. В prod задайте свой `GRAFANA_ADMIN_PASSWORD`.

Если ready = 503: проверить `DATABASE_URL`, логи Postgres, `REDIS_URL`.

## Фоновые тики

```powershell
analitik jobs-tick
analitik jobs-tick --loop --interval-sec 60
```

Тик переводит просроченные `pending` платежи в `expired` и удаляет просроченные сессии. Статус `paid` тик не ставит.

За тот же тик синхронизируется пачка арендаторов с активными магазинами и живым тарифом (`JOBS_SYNC_BATCH`, по умолчанию 5). Истёкший trial в sync не берётся. Курсор хранится в Redis. Это не полный обход всех кабинетов и не измерение нагрузки.

Синхронизация кабинета берёт lock `sync:{user_id}` на 180 с. Повторный запуск в это окно вернёт ошибку «уже выполняется».

Один кабинет:

```powershell
analitik sync --user-id 12
```

`--user-id 0` — локальный legacy-контур. Ключи магазинов арендатора CLI берёт из реестра, не из `.env` оператора.

## Оплата

Webhook: `POST /api/billing/webhook`. Без `YOOKASSA_SHOP_ID` / `YOOKASSA_SECRET_KEY` ответ 503, тариф не активируется. После события статус перепроверяется запросом к API эквайера.

## Staff

```powershell
analitik staff-promote seller@example.com
```

Либо `STAFF_EMAILS` при входе. `SUPPORT_STAFF_KEY` доступ не открывает.

## Redis / Postgres недоступны

- Dev: Redis может упасть в memory-fallback; это видно в `backend`.
- Prod/stage: процесс не стартует без живого Redis и `postgresql://` URL.
- Не переключать prod на SQLite «чтобы поднять сервис».

## Бэкап

- Postgres: `pg_dump` тома `analitik_pg`.
- SQLite dev: копия `data/analitik.db`.
- Секреты магазинов бесполезны без `CREDENTIALS_ENCRYPTION_KEY` — ключ бэкапить отдельно.

## Инцидент: массовые 401/редирект на витрину

1. Проверить, что браузер открывает витрину и кабинет с одним хостом.
2. `GET /api/logout` и повторный вход.
3. Если сессии чистятся слишком рано — смотреть `jobs-tick` и `sessions.expires_at`.
