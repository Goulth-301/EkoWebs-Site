"""Roles: who can open the vendor area, and how an admin gives or removes the vendor role."""
import pytest
from fastapi.testclient import TestClient

from conftest import PASSWORD, USERS, csrf, login
from src.app import auth
from src.app import vendor_catalog as vc
from src.app.main import app

VENDOR = "vera@example.test"


@pytest.fixture(autouse=True)
def vendor_user():
    USERS[VENDOR] = (PASSWORD, "uid-vera", "vendor")
    yield
    USERS.pop(VENDOR, None)


@pytest.fixture(autouse=True)
def empty_catalog():
    """The vendor pages read the catalog: use an empty one in memory, never the real Firestore."""
    vc.use_repo(vc.MemoryCatalogRepo())
    yield
    vc.use_repo(None)


@pytest.fixture
def accounts(monkeypatch):
    """A fake list of Firebase accounts. Returns the list of role changes made."""
    data = {
        "uid-ana": {"uid": "uid-ana", "email": "ana@example.test", "role": "customer", "disabled": False},
        "uid-vera": {"uid": "uid-vera", "email": VENDOR, "role": "vendor", "disabled": False},
        "uid-boss": {"uid": "uid-boss", "email": "boss@example.test", "role": "admin", "disabled": False},
        "uid-max": {"uid": "uid-max", "email": "max@example.test", "role": "admin", "disabled": False},
    }
    changes = []

    def set_role(uid, role):
        changes.append((uid, role))
        data[uid]["role"] = role

    monkeypatch.setattr(auth, "list_accounts", lambda: sorted(data.values(), key=lambda a: a["email"]))
    monkeypatch.setattr(auth, "set_role", set_role)
    return changes


def signed_in(email):
    client = TestClient(app, base_url="https://testserver", follow_redirects=False)
    assert login(client, email).status_code == 303
    return client


def change(client, uid, role, token=True):
    data = {"role": role}
    if token:
        data["csrf_token"] = csrf(client, "/admin/users")
    return client.post(f"/admin/users/{uid}/role", data=data)


# --- who can open what ----------------------------------------------------

def test_vendor_area_needs_vendor_or_admin_role():
    anonymous = TestClient(app, base_url="https://testserver", follow_redirects=False)
    assert anonymous.get("/vendor").status_code == 303          # sent to /login
    assert signed_in("ana@example.test").get("/vendor").status_code == 403
    assert signed_in(VENDOR).get("/vendor").status_code == 200
    assert signed_in("boss@example.test").get("/vendor").status_code == 200


def test_vendor_cannot_open_admin_pages():
    vendor = signed_in(VENDOR)

    assert vendor.get("/admin").status_code == 403
    assert vendor.get("/admin/users").status_code == 403


def test_decide_rules_for_vendor_paths():
    vendor = auth.User(uid="v", email="v@example.test", role="vendor")
    customer = auth.User(uid="c", email="c@example.test", role="customer")

    assert auth.decide("/vendor/products/new", vendor) == "allow"
    assert auth.decide("/vendor/products/new", customer) == "forbidden"
    assert auth.decide("/vendor", None) == "login"


# --- admin: give and remove the vendor role --------------------------------

def test_admin_sees_the_users_list(accounts):
    page = signed_in("boss@example.test").get("/admin/users")

    assert page.status_code == 200
    assert "ana@example.test" in page.text
    assert "Make vendor" in page.text


def test_admin_makes_a_customer_vendor_and_back(accounts):
    boss = signed_in("boss@example.test")

    assert change(boss, "uid-ana", "vendor").status_code == 303
    assert change(boss, "uid-ana", "customer").status_code == 303
    assert accounts == [("uid-ana", "vendor"), ("uid-ana", "customer")]


def test_admin_cannot_change_own_role(accounts):
    assert change(signed_in("boss@example.test"), "uid-boss", "customer").status_code == 403
    assert accounts == []


def test_admin_cannot_change_another_admin(accounts):
    assert change(signed_in("boss@example.test"), "uid-max", "customer").status_code == 403
    assert accounts == []


@pytest.mark.parametrize("role", ["admin", "root", ""])
def test_only_customer_or_vendor_can_be_given(accounts, role):
    assert change(signed_in("boss@example.test"), "uid-ana", role).status_code == 422
    assert accounts == []


def test_role_change_needs_csrf_token(accounts):
    assert change(signed_in("boss@example.test"), "uid-ana", "vendor", token=False).status_code == 403
    assert accounts == []


def test_unknown_account_is_not_found(accounts):
    assert change(signed_in("boss@example.test"), "uid-nobody", "vendor").status_code == 404
    assert accounts == []


def test_customer_and_vendor_cannot_change_roles(accounts):
    for email in ("ana@example.test", VENDOR):
        client = signed_in(email)
        response = client.post("/admin/users/uid-ana/role", data={"role": "vendor"})
        assert response.status_code == 403
    assert accounts == []
