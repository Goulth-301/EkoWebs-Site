"""Price and quantity tampering (ST-01) against a LOCAL copy of the Eko-Webs shop.

It places one honest order and then several orders with tampered fields, and compares
the totals. Run it only against http://127.0.0.1:8000 with a made-up test account.
The password is typed hidden and never saved.
Results are written to tamper-price-results.txt next to this script.
"""
import getpass
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).with_name("tamper-price-results.txt")
lines = []


def say(text=""):
    print(text)
    lines.append(text)


def find_sku(node):
    if isinstance(node, dict):
        if "sku" in node and node.get("stock", 1) >= 1:
            return node["sku"]
        for value in node.values():
            found = find_sku(value)
            if found:
                return found
    elif isinstance(node, list):
        for value in node:
            found = find_sku(value)
            if found:
                return found
    return None


say(f"Price tampering test, {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, target {BASE}")
email = input("Email of a TEST account (for example tester-c@example.com): ").strip()
password = getpass.getpass("Its password (hidden): ")

s = requests.Session()
s.get(f"{BASE}/login", timeout=10)
csrf = s.cookies.get("csrf")
if not csrf:
    sys.exit("No csrf cookie came back. Is the shop running, started with COOKIE_SECURE=0?")
login = s.post(f"{BASE}/login", data={"email": email, "password": password, "csrf_token": csrf},
               allow_redirects=False, timeout=15)
if login.status_code not in (302, 303) or not s.cookies.get("session"):
    sys.exit(f"Login failed (status {login.status_code}). Check the email and password.")
say(f"Logged in as {email}")

sku = find_sku(s.get(f"{BASE}/api/products", timeout=10).json())
if not sku:
    sys.exit("Could not find a phone with stock.")
say(f"Using phone sku {sku}")


def place(label, body):
    r = s.post(f"{BASE}/api/orders", json=body, headers={"x-csrf-token": s.cookies.get("csrf")}, timeout=15)
    try:
        data = r.json()
    except ValueError:
        data = {}
    total = data.get("totalPLN")
    say(f"  {label}: status {r.status_code}, totalPLN {total}")
    return r.status_code, total


say("")
say("Orders (the total must be the same as the honest one, or the request must be refused):")
code, honest = place("1 honest order", {"items": [{"sku": sku, "qty": 1}]})
if code != 201 or honest is None:
    sys.exit("The honest order did not work, so the comparison is not possible. Stop here and tell Shaurya's helper.")

results = []
for label, body in [
    ("2 extra price fields on the item", {"items": [{"sku": sku, "qty": 1, "price": 1, "unitPricePLN": 1}]}),
    ("3 extra price fields at the top level", {"items": [{"sku": sku, "qty": 1}], "price": 1, "totalPLN": 1}),
    ("4 both of the above together", {"items": [{"sku": sku, "qty": 1, "price": 1, "unitPricePLN": 1}], "price": 1, "totalPLN": 1}),
]:
    code, total = place(label, body)
    results.append((label, code, total, total == honest or code >= 400))

say("")
say("Quantity tampering (these must be refused with a 4xx status):")
for label, qty in [("5 quantity -1", -1), ("6 quantity 0", 0), ("7 quantity 21 (limit is 20)", 21)]:
    code, total = place(label, {"items": [{"sku": sku, "qty": qty}]})
    results.append((label, code, total, 400 <= code < 500))

say("")
bad = [r for r in results if not r[3]]
price_ok = all(r[3] for r in results[:3])
qty_ok = all(r[3] for r in results[3:])
say(f"PRICE TAMPERING: {'PASS' if price_ok else 'FAIL'}. "
    + ("All tampered orders got the honest total (or were refused)." if price_ok else "A tampered order got a different total."))
say(f"QUANTITY TAMPERING: {'PASS' if qty_ok else 'FAIL'}. "
    + ("All bad quantities were refused." if qty_ok else "A bad quantity was accepted."))
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"\nSaved to {OUT}")
