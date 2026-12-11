"""Storage for the transaction log.

In production the entries go to Firestore (collection "transactions").
In the tests we use MemoryLogStore instead, which keeps them in a Python list,
so no internet or Firebase account is needed.

Both classes work the same way: save() adds a new entry to the chain, and
has_approved() tells us if an order was already paid.
"""

from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from app.firebase_app import get_db
from app.models import PaymentResponse, TransactionLog
from app.transaction_log import GENESIS_HASH, build_log_entry


class MemoryLogStore:
    """Fake log store for the tests, keeps the entries in a list."""

    def __init__(self):
        self.entries = []

    def save(self, order_id: str, response: PaymentResponse) -> TransactionLog:
        if self.entries:
            prev_hash = self.entries[-1].entryHash
        else:
            prev_hash = GENESIS_HASH
        stan = len(self.entries) + 1

        entry = build_log_entry(order_id, response, stan, prev_hash)
        self.entries.append(entry)
        return entry

    def has_approved(self, order_id: str) -> bool:
        """True if this order already has an approved payment."""
        for entry in self.entries:
            if entry.orderId == order_id and entry.responseCode == "00":
                return True
        return False


class FirestoreLogStore:
    """Saves each entry in the "transactions" collection."""

    def save(self, order_id: str, response: PaymentResponse) -> TransactionLog:
        db = get_db()
        transaction = db.transaction()
        return _save_in_transaction(transaction, db, order_id, response)

    def has_approved(self, order_id: str) -> bool:
        db = get_db()
        query = db.collection("transactions").where(filter=FieldFilter("orderId", "==", order_id))
        for snapshot in query.stream():
            if snapshot.get("responseCode") == "00":
                return True
        return False


@firestore.transactional
def _save_in_transaction(transaction, db, order_id: str, response: PaymentResponse) -> TransactionLog:
    """Reads the end of the chain and writes the new entry in one transaction.
    If two payments come at the same time, Firestore retries one of them,
    so they can't both use the same prevHash."""
    chain_ref = db.collection("transactionsMeta").document("chain")
    chain = chain_ref.get(transaction=transaction)
    if chain.exists:
        prev_hash = chain.get("lastHash")
        stan = chain.get("lastStan") + 1
    else:
        prev_hash = GENESIS_HASH
        stan = 1

    entry = build_log_entry(order_id, response, stan, prev_hash)
    entry_ref = db.collection("transactions").document(entry.stan)
    transaction.create(entry_ref, entry.model_dump())  # create() fails if the doc exists, so we never overwrite a log
    transaction.set(chain_ref, {"lastHash": entry.entryHash, "lastStan": stan})
    return entry