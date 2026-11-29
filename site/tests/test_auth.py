"""Security tests for login, sessions, roles, CSRF, rate limiting and logging.

Firebase is replaced by a small fake, so these tests need no network or keys.
"""
import logging
import re

import pytest
from fastapi.testclient import TestClient

from src.app import auth
from src.app.main import app

PASSWORD = "CorrectHorse-Battery9"
USERS = {  # email -> (password, uid, role)
    "ana@example.test": (PASSWORD, "uid-ana", "customer"),
    "ben@example.test": (PASSWORD, "uid-ben", "customer"),
    "boss@example.test": (PASSWORD, "uid-boss", "admin"),
}


@pytest.fixture(autouse=True)
def fake_firebase(monkeypatch):
    created = []

    def sign_in(email, password):
        user = USERS.get(email)
        return f"tok|{email}" if user and user[0] == password else None

    def create_session(id_token):
        email = id_token.split("|")[1]
        return f"{USERS[email][1]}|{USERS[email][2]}|{email}"

    def read_session(cookie, check_revoked=False):
        try:
            uid, role, email = cookie.split("|")
        except ValueError:
            return None
        return auth.User(uid=uid, email=email, role=role)

    def create_account(email, password):
        if email in USERS:
            return False
        created.append(email)
        USERS[email] = (password, f"uid-{email}", "customer")
        return True

    monkeypatch.setattr(auth, "firebase_sign_in", sign_in)
    monkeypatch.setattr(auth, "create_session", create_session)
    monkeypatch.setattr(auth, "read_session", read_session)
    monkeypatch.setattr(auth, "create_account", create_account)
    monkeypatch.setattr(auth, "revoke_sessions", lambda uid: None)
    monkeypatch.setenv("COOKIE_SECURE", "1")
    auth.reset_limits()
    yield created
    for email in [e for e in USERS if e.startswith("new")]:
        del USERS[email]


@pytest.fixture
def client():
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def csrf(client, path="/login"):
    page = client.get(path)
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


def login(client, email="ana@example.test", password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password,
                                       "csrf_token": csrf(client)})


# --- deny by default and roles -------------------------------------------

def test_logged_out_user_is_sent_to_login(client):
    for path in ("/account", "/admin", "/checkout", "/anything-else"):
        response = client.get(path)
        assert response.status_code == 303 and response.headers["location"] == "/login", path


def test_public_pages_stay_public(client):
    for path in ("/", "/shop", "/login", "/register", "/static/style.css", "/api/products"):
        assert client.get(path).status_code == 200, path


def test_customer_cannot_open_admin_but_admin_can(client):
    login(client, "ana@example.test")
    assert client.get("/account").status_code == 200
    assert client.get("/admin").status_code == 403
    admin_client = TestClient(app, base_url="https://testserver", follow_redirects=False)
    login(admin_client, "boss@example.test")
    assert admin_client.get("/admin").status_code == 200


def test_policy_table():
    customer = auth.User("u", "a@b.test", "customer")
    admin = auth.User("u", "a@b.test", "admin")
    assert auth.decide("/admin", None) == "login"
    assert auth.decide("/admin/orders", customer) == "forbidden"
    assert auth.decide("/admin/orders", admin) == "allow"
    assert auth.decide("/account", None) == "login"
    assert auth.decide("/account", customer) == "allow"
    assert auth.decide("/static/app.js", None) == "allow"


def test_api_docs_are_off(client):
    login(client)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def test_tampered_or_garbage_cookie_is_not_a_login(client):
    client.cookies.set("__Host-session", "garbage")
    assert client.get("/account").status_code == 303


# --- login behaviour -----------------------------------------------------

def test_login_sets_safe_cookie(client):
    response = login(client)
    assert response.status_code == 303 and response.headers["location"] == "/account"
    cookie = next(c for c in response.headers.get_list("set-cookie") if c.startswith("__Host-session="))
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie


def test_wrong_password_and_unknown_user_look_identical(client):
    wrong = login(client, "ana@example.test", "not-the-password")
    unknown = login(client, "nobody@example.test", "whatever-password")
    assert wrong.status_code == unknown.status_code == 401
    assert "Incorrect email or password." in wrong.text and "Incorrect email or password." in unknown.text
    assert "__Host-session" not in wrong.headers.get("set-cookie", "")


def test_csrf_is_required(client):
    client.get("/login")
    missing = client.post("/login", data={"email": "ana@example.test", "password": PASSWORD})
    wrong = client.post("/login", data={"email": "ana@example.test", "password": PASSWORD,
                                        "csrf_token": "x" * 30})
    assert missing.status_code == wrong.status_code == 403
    assert client.get("/account").status_code == 303


def test_brute_force_is_rate_limited(client):
    token = csrf(client)
    for _ in range(5):
        r = client.post("/login", data={"email": "ana@example.test", "password": "bad-password-1",
                                        "csrf_token": token})
        assert r.status_code == 401
    blocked = client.post("/login", data={"email": "ana@example.test", "password": PASSWORD,
                                          "csrf_token": token})
    assert blocked.status_code == 429  # even the right password is refused for now


def test_oversized_form_is_rejected(client):
    token = csrf(client)
    big = client.post("/login", data={"email": "a" * 20000, "password": "x", "csrf_token": token})
    assert big.status_code == 403


def test_logout_needs_csrf_and_clears_cookie(client):
    login(client)
    assert client.post("/logout", data={}).headers["location"] == "/account"
    assert client.get("/account").status_code == 200  # still signed in
    out = client.post("/logout", data={"csrf_token": csrf(client, "/account")})
    assert out.status_code == 303
    assert any("__Host-session=" in c and "Max-Age=0" in c for c in out.headers.get_list("set-cookie"))


# --- registration ---------------------------------------------------------

def test_weak_passwords_are_rejected(client, fake_firebase):
    token = csrf(client, "/register")
    for password in ("short", "x" * 129, "new1@example.test"):
        r = client.post("/register", data={"email": "new1@example.test", "password": password,
                                           "password2": password, "csrf_token": token})
        assert r.status_code == 400, password
    assert fake_firebase == []


def test_register_creates_customer_and_signs_in(client, fake_firebase):
    token = csrf(client, "/register")
    r = client.post("/register", data={"email": "new2@example.test", "password": PASSWORD,
                                       "password2": PASSWORD, "csrf_token": token})
    assert r.status_code == 303 and fake_firebase == ["new2@example.test"]
    assert USERS["new2@example.test"][2] == "customer"
    assert client.get("/admin").status_code == 403


def test_register_cannot_choose_role(client):
    token = csrf(client, "/register")
    client.post("/register", data={"email": "new3@example.test", "password": PASSWORD,
                                   "password2": PASSWORD, "csrf_token": token, "role": "admin"})
    assert USERS["new3@example.test"][2] == "customer"


# --- logging --------------------------------------------------------------

def test_logs_never_contain_passwords_or_emails(client, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    login(client, "ana@example.test", "My-Secret-Pass-123")
    login(client)
    text = caplog.text
    assert "SECURITY event=login outcome=failure" in text
    assert "SECURITY event=login outcome=success" in text
    assert "My-Secret-Pass-123" not in text and PASSWORD not in text
    assert "ana@example.test" not in text


def test_security_headers_also_on_redirects(client):
    response = client.get("/account")
    assert response.status_code == 303
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "strict-transport-security" in response.headers
