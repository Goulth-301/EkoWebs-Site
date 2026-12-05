"""Placing orders: validation, server-side pricing, storage and the ledger.

The browser only sends SKUs and quantities. Prices, names and totals always come from
our catalog on the server, so a customer cannot change what they pay.
Orders hold no names, emails or addresses, only the Firebase user id.
"""
import os
import secrets
from datetime import datetime, timezone

from src.app import auth, ledger
from src.app.catalog import find_variant

MAX_LINES = 10
MAX_QTY = 20
ORDER_ID_PATTERN = r"^[0-9a-f]{16}$"

# Order life cycle. Anything not listed here is refused.
STATUSES = ("placed", "paid", "shipped", "delivered", "cancelled")
TRANSITIONS = {
    "placed": {"paid", "cancelled"},
    "paid": {"shipped", "cancelled"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}
PAYMENT_ROLE = "payment"  # internal actor: only the payment flow uses it. Sessions can never have it (auth.ROLES).
ORDER_LIMIT_PER_USER = auth.RateLimiter(limit=10, window_seconds=3600)


class OrderError(Exception):
    """A problem with the order itself. Carries an HTTP status and a safe message."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


class OrdersUnavailable(Exception):
    """Storage or the ledger key is missing (not the customer's fault)."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def source() -> str:
    default = "firestore" if os.environ.get("CATALOG_SOURCE") == "firestore" else "memory"
    return os.environ.get("ORDERS_SOURCE", default)


_process_secret = secrets.token_hex(32)


def ledger_secret() -> str:
    value = os.environ.get("LEDGER_SECRET", "")
    if len(value) >= 32:
        return value
    if source() == "memory":
        return _process_secret  # local testing only: the data is lost on restart anyway
    raise OrdersUnavailable("LEDGER_SECRET is missing or shorter than 32 characters")


# --- building an order from a request ------------------------------------

def build_order(uid: str, payload) -> dict:
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINES:
        raise OrderError(422, f"An order needs between 1 and {MAX_LINES} items.")
    lines, seen, total = [], set(), 0
    for item in items:
        sku = item.get("sku") if isinstance(item, dict) else None
        qty = item.get("qty") if isinstance(item, dict) else None
        if not isinstance(sku, str) or len(sku) > 40:
            raise OrderError(422, "Invalid item.")
        if type(qty) is not int or not 1 <= qty <= MAX_QTY:  # type() rejects True/False
            raise OrderError(422, f"Quantity must be a whole number from 1 to {MAX_QTY}.")
        if sku in seen:
            raise OrderError(422, "The same item appears twice.")
        seen.add(sku)
        found = find_variant(sku)
        if found is None:
            raise OrderError(422, "One of the items is no longer available.")
        product, variant = found
        if variant.stock < qty:
            raise OrderError(409, f"Not enough stock for {product.name}.")
        total += variant.pricePLN * qty
        lines.append({"sku": sku, "productId": product.id, "name": product.name,
                      "qty": qty, "unitPricePLN": variant.pricePLN})
    created = now_iso()
    return {"id": secrets.token_hex(8), "uid": uid, "items": lines, "totalPLN": total,
            "status": "placed", "createdAt": created, "updatedAt": created}


# --- changing the status --------------------------------------------------

def check_transition(order: dict, new_status: str, actor: "auth.User") -> None:
    """Raise OrderError unless this person may move this order to new_status.

    Admins follow the life cycle above. A customer may only cancel their OWN order,
    and only while it is still "placed".
    """
    if actor.role != "admin" and order["uid"] != actor.uid:
        raise OrderError(404, "Order not found")  # same answer as "does not exist"
    if new_status not in STATUSES:
        raise OrderError(422, "Unknown status.")
    current = order["status"]
    if new_status not in TRANSITIONS.get(current, set()):
        raise OrderError(409, f"An order that is {current} cannot become {new_status}.")
    if actor.role == PAYMENT_ROLE:
        if new_status != "paid":  # an approved payment can only mark the order paid
            raise OrderError(403, "Only the shop can change this status.")
    elif actor.role != "admin":
        if new_status != "cancelled":
            raise OrderError(403, "Only the shop can change this status.")
        if current != "placed":
            raise OrderError(409, "This order can no longer be cancelled online.")


def apply_transition(order: dict, new_status: str, at: str) -> dict:
    return {**order, "status": new_status, "updatedAt": at}


# --- storage --------------------------------------------------------------

class MemoryRepo:
    """Keeps everything in memory. For tests and local use only."""

    def __init__(self):
        self.orders: dict[str, dict] = {}
        self.entries: list[dict] = []
        self.head_value: dict | None = None

    def create(self, order: dict, secret: str) -> dict:
        prev_seq, prev_hash = (self.head_value["seq"], self.head_value["hash"]) if self.head_value else (0, ledger.GENESIS)
        entry = ledger.make_entry(secret, prev_seq, prev_hash, ledger.make_record(order, "created", order["createdAt"]))
        self.orders[order["id"]] = order
        self.entries.append(entry)
        self.head_value = {"seq": entry["seq"], "hash": entry["hash"]}
        return entry

    def transition(self, order_id: str, new_status: str, actor, secret: str, at: str):
        order = self.orders.get(order_id)
        if order is None:
            raise OrderError(404, "Order not found")
        check_transition(order, new_status, actor)
        updated = apply_transition(order, new_status, at)
        prev_seq, prev_hash = (self.head_value["seq"], self.head_value["hash"]) if self.head_value else (0, ledger.GENESIS)
        entry = ledger.make_entry(secret, prev_seq, prev_hash,
                                  ledger.make_record(updated, f"status:{new_status}", at))
        self.orders[order_id] = updated
        self.entries.append(entry)
        self.head_value = {"seq": entry["seq"], "hash": entry["hash"]}
        return updated, entry

    def get(self, order_id: str):
        return self.orders.get(order_id)

    def for_user(self, uid: str) -> list[dict]:
        return [order for order in self.orders.values() if order["uid"] == uid]

    def all_orders(self) -> dict[str, dict]:
        return dict(self.orders)

    def ledger_entries(self) -> list[dict]:
        return list(self.entries)

    def head(self):
        return self.head_value


class FirestoreRepo:
    """Orders in `orders`, ledger entries in `ledger`, the chain end in `config/ledgerHead`.

    The order, the ledger entry and the head are written in ONE transaction, so two
    customers ordering at the same moment can never produce a broken chain.
    """

    def __init__(self, db):
        self.db = db

    def create(self, order: dict, secret: str) -> dict:
        from firebase_admin import firestore

        db = self.db
        head_ref = db.collection("config").document("ledgerHead")

        @firestore.transactional
        def write(transaction):
            snap = head_ref.get(transaction=transaction)
            prev_seq, prev_hash = (snap.get("seq"), snap.get("hash")) if snap.exists else (0, ledger.GENESIS)
            entry = ledger.make_entry(secret, prev_seq, prev_hash,
                                      ledger.make_record(order, "created", order["createdAt"]))
            transaction.set(db.collection("orders").document(order["id"]), order)
            transaction.set(db.collection("ledger").document(f"{entry['seq']:010d}"), entry)
            transaction.set(head_ref, {"seq": entry["seq"], "hash": entry["hash"]})
            return entry

        return write(db.transaction())

    def transition(self, order_id: str, new_status: str, actor, secret: str, at: str):
        """Status change and ledger entry in ONE transaction (reads first, then writes)."""
        from firebase_admin import firestore

        db = self.db
        order_ref = db.collection("orders").document(order_id)
        head_ref = db.collection("config").document("ledgerHead")

        @firestore.transactional
        def write(transaction):
            order_snap = order_ref.get(transaction=transaction)
            head_snap = head_ref.get(transaction=transaction)
            if not order_snap.exists:
                raise OrderError(404, "Order not found")
            order = order_snap.to_dict()
            check_transition(order, new_status, actor)
            updated = apply_transition(order, new_status, at)
            prev_seq, prev_hash = (head_snap.get("seq"), head_snap.get("hash")) if head_snap.exists else (0, ledger.GENESIS)
            entry = ledger.make_entry(secret, prev_seq, prev_hash,
                                      ledger.make_record(updated, f"status:{new_status}", at))
            transaction.set(order_ref, updated)
            transaction.set(db.collection("ledger").document(f"{entry['seq']:010d}"), entry)
            transaction.set(head_ref, {"seq": entry["seq"], "hash": entry["hash"]})
            return updated, entry

        return write(db.transaction())

    def get(self, order_id: str):
        snap = self.db.collection("orders").document(order_id).get()
        return snap.to_dict() if snap.exists else None

    def for_user(self, uid: str) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self.db.collection("orders").where(filter=FieldFilter("uid", "==", uid))
        return [snap.to_dict() for snap in query.stream()]

    def all_orders(self) -> dict[str, dict]:
        return {snap.id: snap.to_dict() for snap in self.db.collection("orders").stream()}

    def ledger_entries(self) -> list[dict]:
        return [snap.to_dict() for snap in self.db.collection("ledger").stream()]

    def head(self):
        snap = self.db.collection("config").document("ledgerHead").get()
        return snap.to_dict() if snap.exists else None


_repo = None


def repo():
    global _repo
    if _repo is None:
        if source() == "firestore":
            from firebase_admin import firestore

            from src.app.firebase_app import ensure_app

            ensure_app()
            _repo = FirestoreRepo(firestore.client())
        else:
            _repo = MemoryRepo()
    return _repo


def use_repo(new_repo) -> None:
    """Swap the storage (used by tests and demo scripts)."""
    global _repo
    _repo = new_repo


def place_order(user: "auth.User", payload) -> dict:
    secret = ledger_secret()  # fail closed before doing any work
    order = build_order(user.uid, payload)
    entry = repo().create(order, secret)
    auth.log.info("LEDGER appended seq=%s hash=%s", entry["seq"], entry["hash"])  # external anchor
    return order


def change_status(actor: "auth.User", order_id: str, new_status: str) -> dict:
    """Move an order to a new status (rules in check_transition). Returns the updated order."""
    import re

    if not re.match(ORDER_ID_PATTERN, order_id or ""):
        raise OrderError(404, "Order not found")
    secret = ledger_secret()  # fail closed
    updated, entry = repo().transition(order_id, new_status, actor, secret, now_iso())
    auth.log.info("LEDGER appended seq=%s hash=%s", entry["seq"], entry["hash"])
    return updated


def mark_paid(uid: str, order_id: str) -> dict:
    """Record an approved payment: placed -> paid, with a ledger entry like any other change."""
    return change_status(auth.User(uid=uid, email="", role=PAYMENT_ROLE), order_id, "paid")


def verify_ledger() -> dict:
    store = repo()
    return ledger.verify(ledger_secret(), store.ledger_entries(), store.all_orders(), store.head())
