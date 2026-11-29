"""Check the real order ledger in Firestore (read-only).

Run from the site/ folder, after `gcloud auth application-default login`:
    ORDERS_SOURCE=firestore LEDGER_SECRET="$(cat ~/Secrets/ledger_secret.txt)" python -m scripts.verify_ledger
Exit code 0 = intact, 1 = problems found.
"""
import sys

from src.app import orders


def main() -> int:
    result = orders.verify_ledger()
    print("Ledger intact." if result["ok"] else "PROBLEMS FOUND:")
    print(f"Entries checked: {result['entries']}  Head: {result['head']}")
    for problem in result["problems"]:
        print(" -", problem)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
