"""Shared test setup: a fake Firebase (no network, no keys) and a fresh order store."""
import re

import pytest
from fastapi.testclient import TestClient

from src.app import auth, orders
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


@pytest.fixture(autouse=True)
def fresh_orders(monkeypatch):
    monkeypatch.setenv("ORDERS_SOURCE", "memory")
    monkeypatch.setenv("LEDGER_SECRET", "test-secret-" + "x" * 40)
    orders.ORDER_LIMIT_PER_USER.hits.clear()
    store = orders.MemoryRepo()
    orders.use_repo(store)
    yield store
    orders.use_repo(None)


@pytest.fixture
def client():
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def csrf(client, path="/login"):
    page = client.get(path)
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


def login(client, email="ana@example.test", password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password,
                                       "csrf_token": csrf(client)})
