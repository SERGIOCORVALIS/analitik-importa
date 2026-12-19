# Публичный лендинг Analitik Importa

**Единственная публичная точка входа** — эта статика (порт **8501**).

Кабинет Streamlit (**LANDING_DASHBOARD_URL**, обычно **:8502**) — бэкенд после входа.
На кабинете нет маркетинговой витрины: гость без сессии перенаправляется сюда.

## Запуск

```bash
# витрина + API регистрации/входа (порт 8501)
python scripts/landing_server.py

# кабинет (порт 8502)
run_dashboard.bat
```

В `.env`:

```
PUBLIC_LANDING_URL=http://127.0.0.1:8501/
LANDING_DASHBOARD_URL=http://127.0.0.1:8502
```

## Поток регистрации (один путь)

1. Модалка на витрине: **email + пароль + согласия**.
2. `GET /api/csrf`, затем `POST /api/register` с `X-CSRF-Token` → пользователь в SQL + HttpOnly cookie `ai_session`.
3. Редирект на `LANDING_DASHBOARD_URL/` без токена в URL → Streamlit читает cookie.
4. При ошибке API — сообщение в модалке, **без** перехода в кабинет.

Вход: `POST /api/login` → та же cookie. Хост витрины и кабинета должен совпадать (`127.0.0.1` или `localhost`).

Сброс пароля: «Забыли пароль?» → `POST /api/password-reset/request`; ссылка из письма `/?reset=…` → `POST /api/password-reset/confirm`. Без SMTP письмо не уходит.

Выход из кабинета: `GET /api/logout` на витрине.

События витрины: `POST /api/event` (`pageview`, CTA, без email). UTM first-touch уходит вместе с регистрацией.

Сбер ID / СберБизнес: ссылки ведут на кабинет `/account?sber=id|biz` с пояснением;
живой OAuth — только при `SBER_ID_*` / `SBER_BIZ_*`.

## Файлы

| Файл | Назначение |
|------|------------|
| `index.html` | Разметка витрины и модалок |
| `styles.css` | Стили |
| `app.js` | Один submit → `/api/register` / `/api/login` |
| `legal-content.js` | Юр. тексты; URL кабинета подставляет `/api/config` |

`file://` без `landing_server.py` не создаёт аккаунт — нужен сервер с API.
