"""Demo of the order ledger catching tampering. Uses made-up data in memory only.

Run from the site/ folder:   python -m scripts.ledger_demo
It never touches Firebase, Azure or the live site.
"""
import copy

from src.app import ledger, orders

SECRET = "demo-secret-" + "d" * 40


def show(title: str, repo: orders.MemoryRepo) -> None:
    result = ledger.verify(SECRET, repo.ledger_entries(), repo.all_orders(), repo.head())
    print(f"\n== {title}")
    print("   RESULT:", "OK, ledger intact" if result["ok"] else "TAMPERING DETECTED")
    for problem in result["problems"]:
        print("   -", problem)


def fresh() -> orders.MemoryRepo:
    repo = orders.MemoryRepo()
    for number in range(1, 4):
        stamp = f"2026-11-29T10:0{number}:00+00:00"
        repo.create({"id": f"{number:016x}", "uid": f"demo-user-{number}",
                     "items": [{"sku": "DEMO-PHONE", "qty": 1, "unitPricePLN": 299900}],
                     "totalPLN": 299900, "status": "placed", "createdAt": stamp, "updatedAt": stamp}, SECRET)
    return repo


good = fresh()
print("Three demo orders were recorded. Each ledger entry contains the hash of the one before it.")
show("1. Untouched data", good)

repo = copy.deepcopy(good)
repo.orders[f"{2:016x}"]["totalPLN"] = 100          # attacker lowers the price in the database
show("2. Attacker changes an order total from 2 999,00 zł to 1,00 zł", repo)

repo = copy.deepcopy(good)
del repo.entries[1]                                  # attacker deletes a ledger entry
show("3. Attacker deletes a ledger entry", repo)

repo = copy.deepcopy(good)
repo.entries[0]["record"]["orderDigest"] = "0" * 64  # attacker edits the record
show("4. Attacker edits a ledger record", repo)

repo = copy.deepcopy(good)
repo.entries.pop()                                   # attacker removes the newest entry
show("5. Attacker removes the newest entry (caught by the recorded head)", repo)
