# Фаза A — изоляция, секреты магазинов, витрина

Контракт (не маркетинг и не обещание нагрузки 1,5 млн).

## Тенант

- Бизнес-таблицы несут `user_id`. `products` уникален по `(user_id, sku)`.
- `LEGACY_TENANT_ID = 0` — CLI, тесты, локальный кабинет без аккаунта.
- Streamlit на каждом прогоне вызывает `bind_tenant(current_user_id())`.
- Удаление аккаунта каскадно стирает склад, заказы сайта, магазины и согласия этого `user_id`.
- Выгрузка ПДн: JSON из раздела «Аккаунт», без `password_hash` и без расшифрованных ключей магазинов.

## Ключи маркетплейсов

- В `shops.credentials_json` пишется `enc:v1:` + Fernet.
- Ключ: `CREDENTIALS_ENCRYPTION_KEY` (или список `CREDENTIALS_ENCRYPTION_KEYS` для ротации).
- UI не показывает полный секрет; пустое поле при сохранении оставляет прежний ключ.
- `SAAS_MODE=true` запрещает копирование ключей магазина в общий `.env`.

Сгенерировать ключ:

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Витрина / auth API

- CORS только allowlist (`PUBLIC_LANDING_URL`, `LANDING_DASHBOARD_URL`, `LANDING_CORS_ORIGINS`).
- Rate-limit по IP и email. В `APP_ENV=prod` без живого Redis — отказ.
- HTTP 500 не возвращает текст исключения.
- `GET /health/live`, `GET /health/ready`.
- Пароль при регистрации — от 10 символов. Существующие более короткие пароли на входе не ломаем.
- Вход/регистрация: `Set-Cookie: ai_session=…; HttpOnly; SameSite=Lax` (в prod ещё `Secure`). Токен не кладётся в URL кабинета.
- Cookie host-only локально: витрина и кабинет должны открываться с одним и тем же хостом (`127.0.0.1` **или** `localhost`, не смесь). На бою `COOKIE_DOMAIN=.analitik-importa.ru`, витрина `analitik-importa.ru`, кабинет `app.analitik-importa.ru`.
- Кабинет восстанавливает сессию из cookie. SQL — источник истины; Redis без живой SQL-строки не пускает.
- Короткий `?handoff=` остаётся одноразовым запасным путём (TTL 5 минут) и после успеха удаляется.
- `GET /api/logout` снимает cookie и SQL-сессию, затем редирект на витрину.
- Сброс пароля: `POST /api/password-reset/request` всегда один публичный ответ; токен 60 минут, одноразовый. Письмо уходит только при настроенном SMTP. Без SMTP публичный текст не обещает отправку.
- Смена пароля и «Выйти везде» гасят все сессии пользователя.
- Истёкший trial или тариф оставляет вход, «Аккаунт», «Оплата», «Помощь» и юридические страницы. Остальной кабинет закрыт до оплаты. Фоновый sync таких арендаторов не запускается.
- Ключ сотрудника сравнивается через `hmac.compare_digest`; отказ и успех пишутся в `staff_audit_log`.
- `APP_ENV=prod`: демо-settle оплаты выключен, пока нет живого эквайера. Явный обход только `ALLOW_BILLING_STUB=true` (не для боя).

## Связанные контуры

Cookie, CSRF, сброс пароля, staff-роль, Postgres, Redis prod, webhook ЮKassa, `/metrics`, SEO витрины — см. [`phase-b-data.md`](phase-b-data.md).

