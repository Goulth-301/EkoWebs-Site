"""Tamper-evident transaction log (ISO 8583 style).

Each entry saves the hash of the entry before it (prevHash) and its own hash
(entryHash). If someone changes or deletes an old entry, the hashes no longer
match, and verify_chain() returns False.
"""

import hashlib
import json

from app.models import PaymentResponse, TransactionLog

# The first entry has no previous entry, so it uses 64 zeros.
GENESIS_HASH = "0" * 64


def calculate_hash(entry_data: dict, prev_hash: str) -> str:
    """Return the SHA-256 hash of an entry's data plus the previous hash."""
    data = dict(entry_data)  # copy, so we don't change the original
    data["transmittedAt"] = data["transmittedAt"].strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    data["prevHash"] = prev_hash
    text = json.dumps(data, sort_keys=True)  # same data -> always the same text
    return hashlib.sha256(text.encode()).hexdigest()


def build_log_entry(order_id: str, response: PaymentResponse, stan: int, prev_hash: str) -> TransactionLog:
    """Create the next log entry from a payment response."""
    entry_data = {
        "mti": "0110",  # authorization response
        "stan": str(stan).zfill(6),  # 1 -> "000001"
        "transmittedAt": response.transmittedAt,
        "panMasked": response.panMasked,
        "processingCode": "000000",  # purchase
        "amount": response.amount,
        "currency": "985",  # ISO code for PLN
        "responseCode": response.responseCode,
        "authCode": response.authCode,
        "orderId": order_id,
    }
    entry_hash = calculate_hash(entry_data, prev_hash)
    return TransactionLog(**entry_data, prevHash=prev_hash, entryHash=entry_hash)


def verify_chain(entries: list[TransactionLog]) -> bool:
    """Return True if no entry was changed, deleted, or moved."""
    expected_prev_hash = GENESIS_HASH
    for entry in entries:
        # 1. Does this entry point to the one before it?
        if entry.prevHash != expected_prev_hash:
            return False

        # 2. Is its own hash still correct?
        entry_data = entry.model_dump()
        del entry_data["prevHash"]
        del entry_data["entryHash"]
        if calculate_hash(entry_data, entry.prevHash) != entry.entryHash:
            return False

        expected_prev_hash = entry.entryHash
    return True