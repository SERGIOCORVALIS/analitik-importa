"""Оставшаяся фаза A: cookie-сессия, одноразовый handoff, сброс пароля, stub billing, staff key."""

from __future__ import annotations

import importlib.util
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from analitik_importa.accounts import hash_session_token, verify_password
from analitik_importa.billing import billing_stub_allowed, settle_payment_stub
from analitik_importa.landing_api import (
    consume_handoff,
    login_from_landing,
    register_from_landing,
    resolve_user_by_handoff,
    resolve_user_by_session_token,
    revoke_user_sessions,
)
from analitik_importa.password_reset import (
    RESET_PUBLIC_MESSAGE,
    RESET_PUBLIC_MESSAGE_NO_SMTP,
    confirm_password_reset,
    request_password_reset,
)
from analitik_importa.privacy import CROSS_BORDER_APPLICABLE_DEFAULT, active_consents
from analitik_importa.session_cookie import (
    COOKIE_NAME,
    session_cookie_header,
    token_from_cookie_header,
)
from analitik_importa.staff_access import record_staff_reply, staff_key_matches
from analitik_importa.storage import Book

ROOT = Path(__file__).resolve().parents[1]


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents(cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT)}


def _register(book: Book, email: str = "seller@example.com") -> dict:
    return register_from_landing(
        book,
        email=email,
        password="secret1234",
        password2="secret1234",
        consents=_consents(),
    )


def test_register_issues_session_token_and_sql_is_source_of_truth(tmp_path: Path) -> None:
    book = Book(tmp_path / "sess.sqlite3")
    result = _register(book)
    assert result["session_token"]
    user = resolve_user_by_session_token(book, result["session_token"])
    assert user is not None
    assert int(user["id"]) == result["user_id"]
    book.delete_session_by_hash(hash_session_token(result["session_token"]))
    from analitik_importa.redis_store import get_redis

    get_redis().put_session(hash_session_token(result["session_token"]), int(result["user_id"]))
    assert resolve_user_by_session_token(book, result["session_token"]) is None


def test_handoff_is_one_time(tmp_path: Path) -> None:
    book = Book(tmp_path / "handoff.sqlite3")
    result = _register(book, email="once@example.com")
    first = consume_handoff(book, result["handoff"])
    assert first is not None
    assert consume_handoff(book, result["handoff"]) is None
    assert resolve_user_by_handoff(book, result["handoff"]) is None
    assert resolve_user_by_session_token(book, result["session_token"]) is not None


def test_password_reset_same_message_and_revokes_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = Book(tmp_path / "reset.sqlite3")
    registered = _register(book, email="reset@example.com")
    captured: dict[str, str] = {}

    def _fake_mail(*, to_addr: str, token: str) -> dict:
        captured["to"] = to_addr
        captured["token"] = token
        return {"ok": True, "queued": False, "detail": "test"}

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_FROM", "noreply@example.test")
    monkeypatch.setattr("analitik_importa.password_reset._send_reset_email", _fake_mail)
    missing = request_password_reset(book, "nobody@example.com")
    found = request_password_reset(book, "reset@example.com")
    assert missing["message"] == RESET_PUBLIC_MESSAGE
    assert found["message"] == RESET_PUBLIC_MESSAGE
    assert captured["token"]
    confirm_password_reset(
        book,
        token=captured["token"],
        password="newsecret99",
        password2="newsecret99",
    )
    user = book.get_user_by_email("reset@example.com")
    assert user is not None
    assert verify_password("newsecret99", user["password_hash"])
    assert resolve_user_by_session_token(book, registered["session_token"]) is None
    with pytest.raises(ValueError, match="устарела"):
        confirm_password_reset(
            book,
            token=captured["token"],
            password="newsecret99",
            password2="newsecret99",
        )
    login = login_from_landing(book, email="reset@example.com", password="newsecret99")
    assert login["ok"] is True


def test_password_reset_without_smtp_does_not_claim_mail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("SMTP_FROM", "")
    monkeypatch.setenv("SMTP_USER", "")
    book = Book(tmp_path / "reset-nosmtp.sqlite3")
    _register(book, email="nosmtp@example.com")
    missing = request_password_reset(book, "nobody@example.com")
    found = request_password_reset(book, "nosmtp@example.com")
    assert missing["message"] == RESET_PUBLIC_MESSAGE_NO_SMTP
    assert found["message"] == RESET_PUBLIC_MESSAGE_NO_SMTP
    assert "отправили" not in found["message"]
    assert found["mail"]["queued"] is True
    assert found["mail"]["ok"] is False


def test_revoke_user_sessions_clears_sql(tmp_path: Path) -> None:
    book = Book(tmp_path / "revoke.sqlite3")
    result = _register(book, email="all@example.com")
    revoke_user_sessions(book, int(result["user_id"]))
    assert resolve_user_by_session_token(book, result["session_token"]) is None
    assert resolve_user_by_handoff(book, result["handoff"]) is None


def test_cookie_header_roundtrip() -> None:
    header = session_cookie_header("tok_abc")
    assert header.startswith(f"{COOKIE_NAME}=tok_abc")
    assert "HttpOnly" in header
    assert "SameSite=Lax" in header
    assert token_from_cookie_header(f"other=1; {COOKIE_NAME}=tok_abc; x=y") == "tok_abc"


def test_billing_stub_blocked_in_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.delenv("ALLOW_BILLING_STUB", raising=False)
    assert billing_stub_allowed() is False
    with pytest.raises(RuntimeError, match="Демо-оплата выключена"):
        settle_payment_stub(
            {
                "plan_id": "starter",
                "method": "sbp_qr",
                "status": "pending",
                "expires_at": "2099-01-01T00:00:00",
            },
            force=True,
        )


def test_staff_key_hmac_and_audit(tmp_path: Path) -> None:
    assert staff_key_matches("abc", "abc") is True
    assert staff_key_matches("abc", "abd") is False
    assert staff_key_matches("short", "longer-key") is False
    assert staff_key_matches("anything", "") is False
    book = Book(tmp_path / "staff.sqlite3")
    registered = _register(book, email="staff@example.com")
    record_staff_reply(book, user_id=int(registered["user_id"]), ok=False)
    record_staff_reply(book, user_id=int(registered["user_id"]), ok=True)
    rows = book._rows("SELECT action FROM staff_audit_log ORDER BY id", ())
    assert [r["action"] for r in rows] == ["support_reply_denied", "support_reply"]


def _load_landing_server():
    spec = importlib.util.spec_from_file_location(
        "landing_server", ROOT / "scripts" / "landing_server.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_loopback_dashboard_follows_landing_host() -> None:
    landing = _load_landing_server()
    assert landing._align_loopback_url("http://127.0.0.1:8502", "localhost:8501") == "http://localhost:8502"
    assert landing._align_loopback_url("http://localhost:8502", "127.0.0.1:8501") == "http://127.0.0.1:8502"


def test_landing_login_sets_httponly_cookie_without_handoff_in_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "http.sqlite3"
    monkeypatch.setenv("ANALITIK_DB", str(db))
    monkeypatch.setenv("DATABASE_URL", "")
    from analitik_importa.config import get_settings

    get_settings.cache_clear()
    book = Book(db)
    _register(book, email="cookie@example.com")
    landing = _load_landing_server()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), landing.LandingHandler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = httpd.server_address[:2]
        conn = HTTPConnection(host, port, timeout=10)
        conn.request("GET", "/api/csrf", headers={"Host": f"{host}:{port}"})
        csrf_resp = conn.getresponse()
        csrf_body = json.loads(csrf_resp.read().decode("utf-8"))
        csrf_cookie = csrf_resp.getheader("Set-Cookie") or ""
        csrf_token = str(csrf_body.get("token") or "")
        assert csrf_resp.status == 200 and csrf_token
        conn.close()
        conn = HTTPConnection(host, port, timeout=10)
        payload = json.dumps({"email": "cookie@example.com", "password": "secret1234"})
        conn.request(
            "POST",
            "/api/login",
            body=payload,
            headers={
                "Content-Type": "application/json",
                "Host": f"{host}:{port}",
                "X-CSRF-Token": csrf_token,
                "Cookie": csrf_cookie.split(";", 1)[0],
            },
        )
        response = conn.getresponse()
        body = json.loads(response.read().decode("utf-8"))
        cookie = response.getheader("Set-Cookie") or ""
        assert response.status == 200
        assert body["ok"] is True
        assert "handoff" not in body
        assert "session_token" not in body
        assert "handoff=" not in body["cabinet_url"]
        assert COOKIE_NAME in cookie
        assert "HttpOnly" in cookie
        token = token_from_cookie_header(cookie.split(";", 1)[0] + ";")
        # Set-Cookie starts with name=value
        token = cookie.split(";", 1)[0].split("=", 1)[1]
        assert resolve_user_by_session_token(Book(db), token) is not None
        conn.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
