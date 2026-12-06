"""Extra security tests from the security testing lead.

See docs/security/security-test-plan.md. The existing tests already cover many attacks
(price tampering, CSRF, another user's order, brute force, admin pages). These tests add
what was missing:

* ST-02: an order that belongs to someone else must look exactly like one that does not exist.
* ST-10: broken or odd input must never show technical details (stack traces, file paths).
* ST-06: the personal-data masking is tested with more formats. Gaps we already know about
  are marked "xfail", which means "we expect this to fail today". They document the gap
  without turning the pipeline red.
"""
import secrets

import pytest

from src.app import pii
from test_orders import order, pick_variant, signed_in

LEAK_MARKERS = ("Traceback", 'File "', "site-packages", ".py", "Exception")


def no_leaks(response):
    return not any(marker in response.text for marker in LEAK_MARKERS)


# --- ST-02: someone else's order looks like a missing one ----------------------------

def test_foreign_and_unknown_orders_look_identical():
    _, variant = pick_variant()
    ana, ben = signed_in("ana@example.test"), signed_in("ben@example.test")
    real_id = order(ana, [{"sku": variant.sku, "qty": 1}]).json()["id"]

    foreign = ben.get(f"/orders/{real_id}")
    unknown = [ben.get(f"/orders/{secrets.token_hex(8)}") for _ in range(50)]

    assert foreign.status_code == 404
    assert all(r.status_code == foreign.status_code for r in unknown)
    assert all(r.text == foreign.text for r in unknown)


# --- ST-10: odd input never shows technical details ----------------------------------

@pytest.mark.parametrize("raw", [
    b'{"items": [',                                   # broken JSON
    b"\xff\xfe\x00",                                  # not even text
    b"null",
    b"[]",
    b'{"items": "x"}',
    b"A" * 100_000,                                   # very large body
    b'{"items": [{"sku": "\' OR 1=1 --", "qty": 1}]}',  # SQL-looking text
])
def test_broken_order_bodies_leak_nothing(raw):
    ana = signed_in("ana@example.test")
    response = order(ana, None, raw=raw)
    assert 400 <= response.status_code < 500
    assert no_leaks(response)


@pytest.mark.parametrize("path", [
    "/product/" + "A" * 5000,
    "/product/..%2f..%2fetc%2fpasswd",
    "/product/%00",
    "/api/products?q=%27%20OR%201%3D1--",
    "/api/products?q=" + "A" * 5000,
    "/orders/%00",
])
def test_odd_urls_never_crash_or_leak(path):
    ana = signed_in("ana@example.test")
    response = ana.get(path)
    assert response.status_code < 500
    assert no_leaks(response)


# --- ST-06: personal data masking ----------------------------------------------------

@pytest.mark.parametrize("text, hidden", [
    ("mail me at ana@example.com", "ana@example.com"),
    ("EMAIL: ANA@EXAMPLE.COM", "ANA@EXAMPLE.COM"),
    ("phone +48 600 123 456", "600 123 456"),
    ("phone 600-123-456", "600-123-456"),
    ("phone 600123456", "600123456"),
    ("card 4111 1111 1111 1111", "4111"),
    ("card 4111-1111-1111-1111", "4111"),
    ("card 4111.1111.1111.1111", "4111"),
    ("card 4111111111111111", "4111"),
    ("card \uff14\uff11\uff11\uff11 \uff11\uff11\uff11\uff11 \uff11\uff11\uff11\uff11 \uff11\uff11\uff11\uff11", "\uff11\uff11\uff11\uff11"),  # full-width digits
    ("my PESEL is 90010112345", "90010112345"),
    ("IBAN PL61 1090 1014 0000 0712 1981 2874", "1090"),
])
def test_known_personal_data_formats_are_masked(text, hidden):
    assert hidden not in pii.mask(text)


@pytest.mark.xfail(reason="Known gap: the masking only recognises emails, cards and long numbers")
@pytest.mark.parametrize("text, hidden", [
    ("ana (at) example (dot) com", "example"),        # written-out email
    ("ana@localhost", "ana@localhost"),              # no dot in the domain
    ("I am Jan Kowalski", "Kowalski"),               # a name
    ("I live at ul. Dluga 5, Krakow", "Dluga"),      # an address
])
def test_known_gaps_in_masking(text, hidden):
    assert hidden not in pii.mask(text)
