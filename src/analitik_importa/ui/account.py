"""Вход, регистрация (152-ФЗ), демо-режим, удаление аккаунта."""

from __future__ import annotations

import json
from datetime import timedelta

import streamlit as st
import streamlit.components.v1 as components

from analitik_importa.accounts import (
    _iso,
    _now,
    hash_session_token,
    new_session_token,
    register_user,
    verify_password,
)
from analitik_importa.privacy import (
    CROSS_BORDER_APPLICABLE_DEFAULT,
    DOCUMENT_VERSION,
    active_consents,
    consents_ok,
    document,
    registration_blocked_reason,
)
from analitik_importa.ui import nav
from analitik_importa.ui.common import book, page_hero


SESSION_USER_KEY = "auth_user_id"
SESSION_TOKEN_KEY = "auth_token"
DEMO_KEY = "demo_mode"


def is_demo_mode() -> bool:
    return bool(st.session_state.get(DEMO_KEY))


def enter_demo_mode() -> None:
    st.session_state[DEMO_KEY] = True
    st.session_state.pop(SESSION_USER_KEY, None)
    st.session_state.pop(SESSION_TOKEN_KEY, None)


def exit_demo_mode() -> None:
    st.session_state[DEMO_KEY] = False


def _public_landing_href() -> str:
    """URL публичной витрины (:8501). Env: PUBLIC_LANDING_URL."""
    from analitik_importa.site_urls import resolved_public_landing_url

    return resolved_public_landing_url()


def _cookie_session_token() -> str:
    from analitik_importa.session_cookie import COOKIE_NAME, token_from_cookie_header

    try:
        cookies = getattr(st.context, "cookies", None)
        if cookies is not None:
            value = cookies.get(COOKIE_NAME) if hasattr(cookies, "get") else None
            if value:
                return str(value).strip()
        headers = getattr(st.context, "headers", None)
        if headers:
            return token_from_cookie_header(headers.get("Cookie") or headers.get("cookie") or "")
    except Exception:
        return ""
    return ""


def _drop_sql_session(token: str) -> None:
    raw = (token or "").strip()
    if not raw:
        return
    token_hash = hash_session_token(raw)
    try:
        book().delete_session_by_hash(token_hash)
    except Exception:
        pass
    try:
        from analitik_importa.redis_store import get_redis

        get_redis().delete_session(token_hash)
    except Exception:
        pass


def _clear_auth_session() -> None:
    token = st.session_state.get(SESSION_TOKEN_KEY) or _cookie_session_token()
    if token:
        _drop_sql_session(str(token))
    st.session_state.pop(SESSION_USER_KEY, None)
    st.session_state.pop(SESSION_TOKEN_KEY, None)
    st.session_state[DEMO_KEY] = False
    st.session_state["ui_surface"] = "cabinet"
    for key in (
        "open_login_dialog",
        "open_reg_dialog",
        "handoff_error",
        "billing_order",
        "subscribe_banner",
    ):
        st.session_state.pop(key, None)


def _landing_logout_href() -> str:
    return _public_landing_href().rstrip("/") + "/api/logout"


def logout_to_landing() -> None:
    """Выход: очистить SQL-сессию, сбросить cookie на витрине, уйти на :8501."""
    _clear_auth_session()
    href = _landing_logout_href()
    components.html(
        f"<script>window.top.location.replace({json.dumps(href)});</script>",
        height=0,
    )
    st.info("Выход выполнен — переход на витрину…")
    st.link_button("На витрину", href, type="primary")
    st.stop()


def logout_everywhere() -> None:
    uid = current_user_id()
    if uid is not None:
        from analitik_importa.landing_api import revoke_user_sessions

        revoke_user_sessions(book(), int(uid))
    logout_to_landing()


def current_user_id() -> int | None:
    uid = st.session_state.get(SESSION_USER_KEY)
    return int(uid) if uid is not None else None


def try_restore_cookie_session() -> bool:
    """Восстановить кабинет по HttpOnly cookie ``ai_session`` с витрины."""
    if current_user_id() is not None or is_demo_mode():
        return False
    token = _cookie_session_token()
    if not token:
        return False
    from analitik_importa.landing_api import resolve_user_by_session_token

    user = resolve_user_by_session_token(book(), token)
    if not user:
        return False
    st.session_state[SESSION_USER_KEY] = int(user["id"])
    st.session_state[SESSION_TOKEN_KEY] = token
    st.session_state["ui_surface"] = "cabinet"
    exit_demo_mode()
    return True


def try_consume_handoff() -> bool:
    """Принять одноразовый handoff (устаревшие ссылки) и открыть 30-дневную сессию."""
    if current_user_id() is not None or is_demo_mode():
        return False
    raw = st.query_params.get("handoff")
    if not raw:
        return False
    token = str(raw).strip()
    from analitik_importa.landing_api import consume_handoff

    user = consume_handoff(book(), token)
    try:
        del st.query_params["handoff"]
    except Exception:
        pass
    if not user:
        st.session_state["handoff_error"] = "Ссылка входа устарела — зарегистрируйтесь или войдите на витрине."
        return False
    _login_session(int(user["id"]))
    return True


def has_cabinet_access() -> bool:
    """True только для реальной сессии или явного демо."""
    return current_user_id() is not None or is_demo_mode()


def current_user_plan_active() -> bool:
    """True, если у сессии живой тариф. Демо тарифом не ограничено."""
    if is_demo_mode():
        return True
    uid = current_user_id()
    if uid is None:
        return False
    from analitik_importa.accounts import subscription_active

    return subscription_active(book().get_user(int(uid)))


def stop_for_expired_plan() -> None:
    """Оставить вход, но закрыть рабочие разделы до оплаты."""
    st.warning("Подписка истекла — выберите тариф. Рабочие разделы кабинета закрыты до оплаты.")
    st.page_link(nav.page("billing"), label="Перейти к оплате", icon=":material/credit_card:")
    st.page_link(nav.page("account"), label="Аккаунт и выгрузка данных", icon=":material/person:")
    st.stop()


def require_cabinet_access(*, allow_demo: bool = True, require_plan: bool = True) -> int | None:
    """Гость без сессии → витрина :8501. Истёкший тариф не открывает рабочие разделы."""
    uid = current_user_id()
    if uid is not None:
        if require_plan and not current_user_plan_active():
            stop_for_expired_plan()
        return uid
    if allow_demo and is_demo_mode():
        return None
    from analitik_importa.ui.landing import redirect_guest_to_vitrine

    redirect_guest_to_vitrine(
        notice="Нужна регистрация или вход на витрине — кабинет только для авторизованных."
    )
    return None  # unreachable; redirect stops


def dashboard_base_url() -> str:
    from analitik_importa.config import get_settings

    return (get_settings().dashboard_url or "").strip().rstrip("/")


def _client_meta() -> tuple[str, str]:
    """IP / UA: Streamlit не всегда отдаёт IP — пишем доступное, иначе localhost."""
    ip = "127.0.0.1"
    ua = ""
    try:
        headers = getattr(st.context, "headers", None)
        if headers:
            ip = (
                headers.get("X-Forwarded-For")
                or headers.get("X-Real-Ip")
                or headers.get("Host")
                or ip
            )
            if isinstance(ip, str) and "," in ip:
                ip = ip.split(",")[0].strip()
            ua = headers.get("User-Agent") or ""
    except Exception:
        pass
    return str(ip)[:64], str(ua)[:256]


def _login_session(user_id: int) -> None:
    token = new_session_token()
    expires = _iso(_now() + timedelta(days=30))
    token_hash = hash_session_token(token)
    book().create_session(user_id, token_hash, expires)
    # Зеркало в Redis (если REDIS_URL задан; иначе memory) — быстрый lookup.
    try:
        from analitik_importa.redis_store import get_redis

        get_redis().put_session(token_hash, int(user_id), ttl_sec=30 * 24 * 3600)
    except Exception:
        pass
    st.session_state[SESSION_USER_KEY] = int(user_id)
    st.session_state[SESSION_TOKEN_KEY] = token
    st.session_state["ui_surface"] = "cabinet"
    exit_demo_mode()


_LEGAL_COMPACT_CSS = """
<style>
.ai-legal-doc {
  font-size: 0.82rem !important;
  line-height: 1.35 !important;
  color: #0f172a !important;
  max-width: 52rem;
  overflow: visible !important;
  max-height: none !important;
}
.ai-legal-doc h2, .ai-legal-doc h3 {
  font-size: 0.95rem !important;
  margin: 0.85rem 0 0.35rem !important;
  line-height: 1.25 !important;
}
.ai-legal-doc p, .ai-legal-doc li {
  margin: 0.25rem 0 !important;
  font-size: 0.82rem !important;
  line-height: 1.35 !important;
}
.ai-legal-doc ul { margin: 0.2rem 0 0.4rem 1.1rem !important; padding: 0 !important; }
</style>
"""


def _render_legal_body(body: str) -> None:
    """Компактная вёрстка полного текста; страница должна скроллиться вместе с кабинетом."""
    import html as _html
    import re

    st.markdown(_LEGAL_COMPACT_CSS, unsafe_allow_html=True)
    blocks = re.split(r"\n{2,}", (body or "").strip())
    parts: list[str] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if lines[0].startswith("## "):
            parts.append(f"<h2>{_html.escape(lines[0][3:])}</h2>")
            rest = lines[1:]
            if rest:
                parts.append("<p>" + _html.escape(" ".join(rest)) + "</p>")
            continue
        if all(ln.startswith("- ") for ln in lines):
            items = "".join(f"<li>{_html.escape(ln[2:])}</li>" for ln in lines)
            parts.append(f"<ul>{items}</ul>")
            continue
        parts.append("<p>" + _html.escape(" ".join(lines)) + "</p>")
    st.markdown('<div class="ai-legal-doc">' + "".join(parts) + "</div>", unsafe_allow_html=True)


def page_privacy_policy() -> None:
    doc = document("privacy_policy")
    page_hero("🔒", doc["title"], f"152-ФЗ · 149-ФЗ · версия {DOCUMENT_VERSION} · можно перечитать после согласия")
    _render_legal_body(doc["body"])
    st.page_link(nav.page("account"), label="К аккаунту", icon=":material/person:")


def page_user_agreement() -> None:
    doc = document("user_agreement")
    page_hero("📜", doc["title"], f"Версия {DOCUMENT_VERSION} · полный текст, компактная вёрстка")
    _render_legal_body(doc["body"])
    st.page_link(nav.page("account"), label="К аккаунту", icon=":material/person:")


def page_legal_doc() -> None:
    """Универсальная страница полного текста согласия (?doc=...)."""
    key = st.query_params.get("doc") or st.session_state.get("legal_doc") or "privacy_policy"
    try:
        doc = document(str(key))
    except KeyError:
        st.error("Документ не найден")
        return
    page_hero("📄", doc["title"], f"Версия {DOCUMENT_VERSION}")
    _render_legal_body(doc["body"])
    st.page_link(nav.page("account"), label="Назад к аккаунту", icon=":material/arrow_back:")


def _landing_handoff_banner() -> str:
    """Если пришли с публичного лендинга — подсказка и телефон из query (не логин)."""
    qp = st.query_params
    if qp.get("from") != "landing":
        return ""
    phone_digits = "".join(ch for ch in str(qp.get("phone") or "") if ch.isdigit())
    if phone_digits.startswith("8") and len(phone_digits) == 11:
        phone_digits = "7" + phone_digits[1:]
    pretty = ""
    if len(phone_digits) == 11 and phone_digits.startswith("7"):
        pretty = (
            f"+7({phone_digits[1:4]})-{phone_digits[4:7]}-"
            f"{phone_digits[7:9]}-{phone_digits[9:11]}"
        )
    trial = qp.get("trial") == "1"
    bits = ["Вы перешли с публичного лендинга."]
    if trial:
        bits.append("Пробный период активируется после регистрации email + согласий 152-ФЗ.")
    if pretty:
        bits.append(f"Телефон с формы: **{pretty}** — укажите email и пароль ниже.")
    if qp.get("marketing") == "1":
        bits.append("Отмечен интерес к рекламным коммуникациям (зафиксируйте согласия при регистрации).")
    st.info(" ".join(bits))
    return pretty


def page_account() -> None:
    page_hero(
        "👤",
        "Аккаунт",
        "Профиль, магазины, подписка и согласия 152-ФЗ.",
    )

    if try_restore_cookie_session() or try_consume_handoff():
        st.success("Вход выполнен.")
        st.rerun()
        return

    if is_demo_mode():
        st.info("**Демо-режим.** Персональные данные не запрашиваются и не сохраняются.")
        if st.button("Выйти из демо", key="exit_demo"):
            logout_to_landing()
        if st.button("На главную", key="demo_home"):
            st.switch_page(nav.page("home"))
        return

    uid = current_user_id()
    if not uid:
        # Регистрация/вход — только на витрине :8501, не в кабинете.
        from analitik_importa.ui.landing import redirect_guest_to_vitrine

        redirect_guest_to_vitrine(
            notice="Войдите или зарегистрируйтесь на витрине, затем откроется кабинет."
        )
        return

    _render_account_profile(int(uid))


def _render_account_profile(uid: int) -> None:
    """Полная карточка аккаунта: email, подписка, кабинеты МП, согласия, входы.

    Не падает на отсутствующих полях после handoff с витрины.
    """
    from analitik_importa.accounts import PLANS, subscription_active
    from analitik_importa.storage import SHOP_CHANNELS

    try:
        user = book().get_user(uid)
    except Exception as exc:
        st.error(f"Не удалось загрузить профиль: {exc}")
        if st.button("На главную", key="acc_err_home"):
            st.switch_page(nav.page("home"))
        return

    if not user:
        st.warning("Сессия есть, но пользователь в базе не найден. Войдите снова.")
        st.session_state.pop(SESSION_USER_KEY, None)
        st.session_state.pop(SESSION_TOKEN_KEY, None)
        return

    email = str(user.get("email") or "—")
    name = str(user.get("name") or "").strip() or "—"
    plan_id = str(user.get("plan_id") or "trial")
    plan_name = (PLANS.get(plan_id) or {}).get("name") or plan_id
    expires = str(user.get("plan_expires_at") or "—")
    created = str(user.get("created_at") or "—")
    active = subscription_active(user)
    status_label = "активна" if active else "истекла / неактивна"

    reg_ip = "—"
    try:
        cons_preview = book().consents_for_user(uid)
        if cons_preview:
            reg_ip = str(cons_preview[-1].get("ip_address") or cons_preview[0].get("ip_address") or "—")
    except Exception:
        pass

    st.success(f"Вы вошли как **{email}**")
    if not active:
        st.warning("Подписка истекла. Рабочие разделы кабинета закрыты, пока не оплачен тариф.")
        st.page_link(nav.page("billing"), label="Оплатить тариф", icon=":material/credit_card:")
    st.markdown("#### Информация об аккаунте")
    st.markdown(
        f"- **Email:** `{email}`\n"
        f"- **Имя:** {name}\n"
        f"- **Тариф:** {plan_name} (`{plan_id}`)\n"
        f"- **Подписка:** {status_label}\n"
        f"- **Дата регистрации:** {created}\n"
        f"- **IP при согласии/регистрации:** `{reg_ip}`\n"
        f"- **Действует до:** {expires}\n"
        f"- **user_id:** `{uid}`"
    )

    st.markdown("#### Кабинеты маркетплейсов")
    st.caption(
        "Один аккаунт — много кабинетов МП (Ozon, WB, eBay…). "
        "Отдельный login на каждый магазин не создаётся."
    )
    try:
        shops = book().shops(active_only=True, user_id=uid)
    except Exception:
        shops = []
    if not shops:
        st.info("Пока нет привязанных кабинетов. Добавьте в «Регистрация магазинов» / «Каналы».")
        st.page_link(nav.page("shops"), label="Регистрация магазинов", icon=":material/add_business:")
    else:
        for shop in shops:
            ch = SHOP_CHANNELS.get(shop.get("channel"), shop.get("channel"))
            st.markdown(
                f"- **{shop.get('name') or 'Магазин'}** · {ch} · статус `{shop.get('status') or '—'}`"
            )
        st.page_link(nav.page("shops"), label="Управление магазинами", icon=":material/store:")

    st.markdown("#### Последние входы")
    try:
        sessions = book().list_sessions_for_user(uid, limit=10)
    except Exception:
        sessions = []
    if not sessions:
        st.caption("История сессий пока пуста.")
    else:
        for srow in sessions:
            st.caption(
                f"Сессия #{srow.get('id')} · создана {srow.get('created_at') or '—'} · "
                f"до {srow.get('expires_at') or '—'}"
            )

    cons = []
    try:
        cons = book().consents_for_user(uid)
    except Exception:
        cons = []
    with st.expander("Сохранённые согласия (дата · IP)", expanded=False):
        if not cons:
            st.caption("Согласия не найдены.")
        else:
            for row in cons:
                st.caption(
                    f"{row.get('consent_type') or '—'} · v{row.get('document_version') or '—'} · "
                    f"{row.get('accepted_at') or '—'} · IP {row.get('ip_address') or '—'}"
                )
    with st.expander("Документы (перечитать)", expanded=False):
        st.page_link(nav.page("privacy"), label="Политика конфиденциальности", icon=":material/policy:")
        st.page_link(nav.page("agreement"), label="Пользовательское соглашение", icon=":material/description:")

    with st.expander("Скачать мои данные", expanded=False):
        st.caption(
            "Выгрузка аккаунта, согласий, платежей и магазинов. "
            "Пароль и ключи Seller API в файл не попадают."
        )
        if st.button("Подготовить JSON", key="acc_export_pd"):
            from analitik_importa.pd_export import export_user_personal_data

            payload = export_user_personal_data(book(), uid)
            st.session_state["acc_export_json"] = json.dumps(payload, ensure_ascii=False, indent=2)
        exported = st.session_state.get("acc_export_json")
        if exported:
            st.download_button(
                "Скачать analitik-account.json",
                exported.encode("utf-8"),
                file_name="analitik-account.json",
                mime="application/json",
                key="acc_export_download",
            )

    with st.expander("Сменить пароль", expanded=False):
        with st.form("acc_change_password"):
            current_pwd = st.text_input("Текущий пароль", type="password")
            new_pwd = st.text_input("Новый пароль (мин. 10 символов)", type="password")
            new_pwd2 = st.text_input("Повтор нового пароля", type="password")
            saved = st.form_submit_button("Сохранить пароль")
        if saved:
            from analitik_importa.accounts import change_user_password

            try:
                change_user_password(
                    book(),
                    user_id=uid,
                    current_password=current_pwd,
                    new_password=new_pwd,
                    new_password2=new_pwd2,
                )
                _login_session(uid)
                st.success("Пароль обновлён. Другие устройства вышли из аккаунта.")
            except ValueError as exc:
                st.error(str(exc))

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button("Оплата / тарифы", width="stretch", key="acc_billing"):
            st.switch_page(nav.page("billing"))
    with c2:
        if st.button("Выйти", width="stretch", key="acc_logout"):
            logout_to_landing()
    with c3:
        if st.button("Выйти везде", width="stretch", key="acc_logout_all"):
            logout_everywhere()
    with c4:
        if st.button("Удалить аккаунт и данные", type="secondary", width="stretch", key="acc_delete"):
            book().delete_user_and_data(uid)
            logout_to_landing()


def _account_guest_forms() -> None:
    """Вход / регистрация / демо для гостя."""
    err = st.session_state.pop("handoff_error", None)
    if err:
        st.warning(err)

    sber_kind = str(st.query_params.get("sber") or "").strip().lower()
    if sber_kind in ("id", "biz"):
        try:
            del st.query_params["sber"]
        except Exception:
            pass
        st.info(
            "Вы перешли со Сбер ID с витрины. Живой OAuth включается только после "
            "`SBER_ID_*` / `SBER_BIZ_*` в окружении — иначе войдите по email ниже."
        )

    _landing_handoff_banner()

    # Регистрация с витрины (:8501) — основной путь. Здесь: вход + запасная регистрация + демо.
    tab_login, tab_reg, tab_demo = st.tabs(["Вход", "Регистрация", "Демо"])

    with tab_demo:
        st.markdown(
            "Посмотрите кабинет **без регистрации и без ввода персональных данных**. "
            "Демо-данные помечены отдельно; для работы с вашими магазинами нужна регистрация."
        )
        if st.button("Войти в демо", type="primary", key="btn_demo"):
            enter_demo_mode()
            st.switch_page(nav.page("home"))

    with tab_login:
        handoff_email = ""
        if st.query_params.get("from") == "landing" and st.query_params.get("login") == "1":
            handoff_email = str(st.query_params.get("email") or "").strip()
            st.info("Продолжите вход: введите пароль и нажмите «Войти».")
        with st.form("login_form"):
            email = st.text_input("Email", value=handoff_email)
            password = st.text_input("Пароль", type="password")
            ok = st.form_submit_button("Войти", type="primary")
        if ok:
            user = book().get_user_by_email(email)
            if not user or not verify_password(password, user.get("password_hash") or ""):
                st.error("Неверный email или пароль")
            else:
                _login_session(int(user["id"]))
                st.success("Вход выполнен")
                st.switch_page(nav.page("home"))

        st.divider()
        st.caption("Вход через Сбер (каркас OAuth — без ключей приложения живой вход невозможен)")
        from analitik_importa.sber_auth import SberOAuthConfig, build_sber_biz_authorize_url, build_sber_id_authorize_url, new_oidc_nonce, new_oidc_state

        cfg = SberOAuthConfig.from_env()
        if not cfg.sber_id_ready() and not cfg.sber_biz_ready():
            st.warning(
                "**Почему «Сбер» не работает:** у вас может быть карта/кабинет Сбербанка, но в Analitik Importa "
                "не подключено **партнёрское приложение** у Сбера. В `.env` сейчас нет "
                "`SBER_ID_CLIENT_ID` / `SBER_BIZ_CLIENT_ID` — запросы к "
                "`https://id.sber.ru/.../authorize.do` и `https://sbi.sberbank.ru/.../oauth/authorize` "
                "не запускаются. Обмен `code→token` в коде — заглушка (`NotImplementedError`), "
                "пока не выдадут секреты и (для Сбер ID) сертификат mTLS."
            )
            with st.expander("Что запросить у Сбера / оформить"):
                st.markdown(
                    """
**Сбер ID (физлица, developers.sber.ru → Сбер ID)**  
1. Регистрация организации на портале Сбер ID, оферта через ЭДО  
2. `client_id`, `client_secret`  
3. `redirect_uri` (HTTPS callback вашего сайта, без GET-параметров в реестре)  
4. Сертификат безопасности / mTLS (часто обязателен для token/userInfo)  
5. Согласованный `scope` (`openid`, `name`, `email`, `mobile`, …)  

**СберБизнес ID (ЮЛ/ИП, Sber API)**  
1. Личный кабинет Sber API / СберБизнес  
2. `client_id`, `client_secret`  
3. `redirect_uri` (можно несколько через `;` в ЛК)  
4. Scope v2 (`openid` + нужные claims)  
5. При работе с API — интервал ≥ 2 с между запросами, логирование обмена  

**Оплата (СБП / карта) — отдельно от входа**  
1. Договор интернет-эквайринга / СБП как мерчант  
2. `merchant_id` / terminal / member id СБП  
3. Ключи платёжного API эквайера (не путать с Сбер ID)  
4. Callback URL успешной/неуспешной оплаты  

Пока этого нет — пользуйтесь обычной регистрацией по email или демо.
                    """
                )
        s1, s2 = st.columns(2)
        with s1:
            if st.button("Войти через Сбер ID", width="stretch", key="sber_id_btn"):
                if not cfg.sber_id_ready():
                    st.error(
                        "Сбер ID: нет `SBER_ID_CLIENT_ID` и `SBER_ID_REDIRECT_URI` в `.env`. "
                        "Эндпоинт authorize не вызывается. Зарегистрируйте приложение на "
                        "developers.sber.ru (Сбер ID)."
                    )
                else:
                    try:
                        st.session_state["sber_oauth_state"] = new_oidc_state()
                        st.session_state["sber_oauth_nonce"] = new_oidc_nonce()
                        url = build_sber_id_authorize_url(
                            cfg,
                            state=st.session_state["sber_oauth_state"],
                            nonce=st.session_state["sber_oauth_nonce"],
                        )
                        st.link_button("Перейти на страницу Сбер ID", url, width="stretch")
                    except Exception as exc:
                        st.error(f"Сбер ID: {exc}")
        with s2:
            if st.button("Войти через СберБизнес ID", width="stretch", key="sber_biz_btn"):
                if not cfg.sber_biz_ready():
                    st.error(
                        "СберБизнес ID: нет `SBER_BIZ_CLIENT_ID` и `SBER_BIZ_REDIRECT_URI` в `.env`. "
                        "Эндпоинт `sbi.sberbank.ru/.../oauth/authorize` не вызывается."
                    )
                else:
                    try:
                        st.session_state["sber_oauth_state"] = new_oidc_state()
                        st.session_state["sber_oauth_nonce"] = new_oidc_nonce()
                        url = build_sber_biz_authorize_url(
                            cfg,
                            state=st.session_state["sber_oauth_state"],
                            nonce=st.session_state["sber_oauth_nonce"],
                        )
                        st.link_button("Перейти на страницу СберБизнес ID", url, width="stretch")
                    except Exception as exc:
                        st.error(f"СберБизнес ID: {exc}")

    with tab_reg:
        st.caption("Для регистрации необходимо принять обязательные согласия (152-ФЗ).")
        st.page_link(nav.page("privacy"), label="Политика конфиденциальности", icon=":material/policy:")
        st.page_link(nav.page("agreement"), label="Пользовательское соглашение", icon=":material/description:")

        # Без st.form: галочки сразу влияют на disabled у кнопки (в форме Streamlit
        # не отдаёт значения чекбоксов до submit — кнопка всегда была «активна»).
        name = st.text_input("Имя (необязательно)", key="reg_name")
        email = st.text_input("Email", key="reg_email")
        password = st.text_input("Пароль (мин. 10 символов)", type="password", key="reg_pwd")
        password2 = st.text_input("Повтор пароля", type="password", key="reg_pwd2")

        st.markdown("#### Согласия и соглашения")
        accepted: dict[str, bool] = {}
        for c in active_consents(cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT):
            if c.doc_key == "privacy_policy":
                link_note = " — см. страницу «Политика конфиденциальности»"
            elif c.doc_key == "user_agreement":
                link_note = " — см. страницу «Пользовательское соглашение»"
            else:
                link_note = ""
            accepted[c.key] = st.checkbox(
                f"{'*' if c.required else ''} {c.title}. {c.summary}{link_note}",
                key=f"consent_{c.key}",
            )
            if c.doc_key not in ("privacy_policy", "user_agreement"):
                with st.expander(f"Текст: {c.title}"):
                    st.markdown(document(c.doc_key)["body"])

        ready = consents_ok(accepted, cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT)
        if not ready:
            st.caption("Отметьте все обязательные согласия (*) — после этого кнопка регистрации станет активной.")

        clicked = st.button(
            "Зарегистрироваться",
            type="primary",
            disabled=not ready,
            key="reg_submit",
        )
        if clicked:
            if not email.strip() or "@" not in email:
                st.error("Укажите корректный email")
            elif len(password or "") < 10:
                st.error("Пароль не короче 10 символов")
            elif password != password2:
                st.error("Пароли не совпадают")
            else:
                block = registration_blocked_reason(
                    accepted,
                    demo=False,
                    cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT,
                )
                if block:
                    st.error(block)
                else:
                    ip, ua = _client_meta()
                    try:
                        user = register_user(
                            book(),
                            email=email,
                            password=password,
                            name=name,
                            accepted_consents=accepted,
                            ip_address=ip,
                            user_agent=ua,
                            cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT,
                        )
                        _login_session(int(user["id"]))
                        st.success("Регистрация выполнена. Пробный период активирован.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
