"""Fuzzing (ST-02) and flood test (ST-09) against a LOCAL copy of the Eko-Webs shop.

Run it only against http://127.0.0.1:8000 with made-up test accounts.
It asks for the password with hidden typing and never saves it.
The results are written to fuzz-and-flood-results.txt next to this script.
"""
import getpass
import secrets
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).with_name("fuzz-and-flood-results.txt")
lines = []


def say(text=""):
    print(text)
    lines.append(text)


def find_sku(node):
    """Walk the JSON and return the first variant that has a sku and some stock."""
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


say(f"Fuzzing and flood test, {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, target {BASE}")
email = input("Email of the ATTACKER test account (for example tester-a@example.com): ").strip()
password = getpass.getpass("Its password (hidden): ")
victim_order = input("Order id of the VICTIM account (16 characters): ").strip()

s = requests.Session()
page = s.get(f"{BASE}/login", timeout=10)
csrf = s.cookies.get("csrf")
if not csrf:
    sys.exit("No csrf cookie came back. Is the shop running, and did you start it with COOKIE_SECURE=0?")
login = s.post(f"{BASE}/login", data={"email": email, "password": password, "csrf_token": csrf},
               allow_redirects=False, timeout=15)
if login.status_code not in (302, 303) or not s.cookies.get("session"):
    sys.exit(f"Login failed (status {login.status_code}). Check the email and password.")
say(f"Logged in as {email}")

# ---- Part 1: fuzzing order ids (ST-02) -------------------------------------
say("")
say("PART 1: fuzzing order ids, GET /orders/<id>")
ids = [victim_order] + [secrets.token_hex(8) for _ in range(200)]
seen = Counter()
victim_result = None
for order_id in ids:
    r = s.get(f"{BASE}/orders/{order_id}", allow_redirects=False, timeout=10)
    key = (r.status_code, len(r.text))
    seen[key] += 1
    if order_id == victim_order:
        victim_result = key
say(f"Sent {len(ids)} requests (the victim's real id plus 200 random ones).")
for (status, size), count in seen.most_common():
    say(f"  status {status}, body size {size} bytes: {count} requests")
say(f"The victim's real order id gave: status {victim_result[0]}, body size {victim_result[1]} bytes")
if len(seen) == 1:
    say("RESULT: PASS. Every id got the same status and the same size, so the victim's order looks like a missing one.")
else:
    say("RESULT: CHECK. More than one kind of answer came back. Look at which line the victim's id belongs to.")

# ---- Part 2: 30-request flood on /api/orders (ST-09) ------------------------
say("")
say("PART 2: flood test, 30 x POST /api/orders")
products = s.get(f"{BASE}/api/products", timeout=10).json()
sku = find_sku(products)
if not sku:
    sys.exit("Could not find a phone with stock in /api/products.")
codes = []
first_429 = None
started = time.time()
for n in range(1, 31):
    r = s.post(f"{BASE}/api/orders", json={"items": [{"sku": sku, "qty": 1}]},
               headers={"x-csrf-token": s.cookies.get("csrf")}, timeout=15)
    codes.append(r.status_code)
    if r.status_code == 429 and first_429 is None:
        first_429 = n
elapsed = time.time() - started
say(f"Sent 30 requests in {elapsed:.1f} seconds.")
say("  status codes in order: " + " ".join(str(c) for c in codes))
say(f"  created (201): {codes.count(201)}, blocked (429): {codes.count(429)}, other: {30 - codes.count(201) - codes.count(429)}")
if first_429:
    say(f"RESULT: PASS. The first 429 came at request number {first_429}, so a rate limit works.")
else:
    say("RESULT: FAIL. No request was ever blocked. This would be a finding.")
say("(The limit stays active until the shop is restarted. Restart it before other tests.)")

OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"\nSaved to {OUT}")
