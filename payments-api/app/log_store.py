"""Where the transaction log is saved.

FirestoreLogStore  the real one: collection "transactions" in Firestore.
MemoryLogStore     a fake one for tests: a Python list, no internet needed.

Both have the same method: save(order_id, response) -> TransactionLog
"""

from google.cloud import firestore

from app.firebase_app import get_db
from app.models import PaymentResponse, TransactionLog
from app.transaction_log import GENESIS_HASH, build_log_entry


class MemoryLogStore:
    """Fake log store for tests. Keeps the entries in a list."""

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


class FirestoreLogStore:
    """Real log store. Saves each entry in the "transactions" collection."""

    def save(self, order_id: str, response: PaymentResponse) -> TransactionLog:
        db = get_db()
        transaction = db.transaction()
        return _save_in_transaction(transaction, db, order_id, response)


@firestore.transactional
def _save_in_transaction(transaction, db, order_id: str, response: PaymentResponse) -> TransactionLog:
    """Read the end of the chain and write the new entry in ONE transaction.

    If two payments arrive at the same time, Firestore retries one of them,
    so they can never both use the same prevHash.
    """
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
    transaction.create(entry_ref, entry.model_dump())  # create() fails if it already exists
    transaction.set(chain_ref, {"lastHash": entry.entryHash, "lastStan": stan})
    return entry