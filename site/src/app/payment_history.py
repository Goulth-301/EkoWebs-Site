"""The payment attempts of an order, read from payments-api's log (Firestore "transactions").

- The site only READS this log. payments-api is the only service that writes it.
- Only safe fields leave this module: no hashes, and from the masked card number
  only the last 4 digits ("411111******1111" -> "1111").
- Uses the same storage as the orders: Firestore when orders are in Firestore,
  otherwise an empty in-memory list (local testing). Tests swap it with use_history().
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from src.app import auth, orders

RESULTS = {"00": "Approved", "51": "Declined: insufficient funds", "54": "Declined: expired card"}
PAID_STATUSES = ("paid", "shipped", "delivered")  # an invoice exists only for these
MAX_ATTEMPTS = 50


def safe_attempt(entry: dict) -> dict:
    """One log entry, reduced to what the customer may see."""
    pan = str(entry.get("panMasked", ""))
    when = entry.get("transmittedAt")
    if isinstance(when, datetime):  # Firestore gives a datetime, tests may give text
        when = when.astimezone(timezone.utc).isoformat(timespec="seconds")
    code = str(entry.get("responseCode", ""))
    amount = entry.get("amount")
    return {
        "stan": str(entry.get("stan", "")),
        "at": str(when or ""),
        "approved": code == "00",
        "result": RESULTS.get(code, "Not approved"),
        "authCode": str(entry.get("authCode") or "") if code == "00" else "",
        "cardLast4": pan[-4:] if re.fullmatch(r"[0-9*]{12,19}", pan) else "????",
        "amount": amount if type(amount) is int else None,
    }


class MemoryPaymentHistory:
    """Log entries in a list. For tests and local use."""

    def __init__(self):
        self.entries: list[dict] = []

    def for_order(self, order_id: str) -> list[dict]:
        return [dict(entry) for entry in self.entries if entry.get("orderId") == order_id][:MAX_ATTEMPTS]


class FirestorePaymentHistory:
    """The real log: collection "transactions", written by payments-api."""

    def __init__(self, db):
        self.db = db

    def for_order(self, order_id: str) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = (self.db.collection("transactions")
                 .where(filter=FieldFilter("orderId", "==", order_id)).limit(MAX_ATTEMPTS))
        return [snapshot.to_dict() or {} for snapshot in query.stream()]


_history = None


def use_history(history) -> None:
    """Tests call this with a MemoryPaymentHistory; None goes back to the default."""
    global _history
    _history = history


def history():
    global _history
    if _history is None:
        if orders.source() == "firestore":
            from firebase_admin import firestore

            from src.app.firebase_app import ensure_app

            ensure_app()
            _history = FirestorePaymentHistory(firestore.client())
        else:
            _history = MemoryPaymentHistory()
    return _history


def attempts(order_id: str) -> list[dict] | None:
    """The order's payment attempts, oldest first. None if the log cannot be read right now."""
    try:
        entries = history().for_order(order_id)
    except Exception as exc:
        auth.log.error("SECURITY event=payment_history outcome=unavailable reason=%s", type(exc).__name__)
        return None
    return sorted((safe_attempt(entry) for entry in entries), key=lambda attempt: attempt["stan"])


def invoice_payment(order: dict, order_attempts: list[dict] | None) -> dict | None:
    """The approved payment an invoice can be based on, or None.

    Needs: the order is paid (or later), the log has an approved payment for it,
    and that payment is for exactly the order's total.
    """
    if not order_attempts or order.get("status") not in PAID_STATUSES:
        return None
    for attempt in reversed(order_attempts):
        if attempt["approved"]:
            if attempt["amount"] != order.get("totalPLN"):
                auth.log.error("SECURITY event=invoice outcome=amount_mismatch order=%s", order.get("id"))
                return None
            return attempt
    return None
