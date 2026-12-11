"""Transaction log with a hash chain.

Each entry saves the hash of the one before (prevHash) and its own (entryHash).
If someone changes or deletes an old entry the hashes don't match anymore,
and verify_chain() returns False.
"""

import hashlib
import json

from app.models import PaymentResponse, TransactionLog

# the first entry has nothing before it, so it points to 64 zeros
GENESIS_HASH = "0" * 64


def calculate_hash(entry_data: dict, prev_hash: str) -> str:
    """SHA-256 of the entry data plus the previous hash."""
    data = dict(entry_data)
    data["transmittedAt"] = data["transmittedAt"].strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    data["prevHash"] = prev_hash
    text = json.dumps(data, sort_keys=True)  # sorted keys, so the same data always gives the same hash
    return hashlib.sha256(text.encode()).hexdigest()


def build_log_entry(order_id: str, response: PaymentResponse, stan: int, prev_hash: str) -> TransactionLog:
    """Builds the next log entry from a payment response."""
    entry_data = {
        "mti": "0110",  # authorization response
        "stan": str(stan).zfill(6),
        "transmittedAt": response.transmittedAt,
        "panMasked": response.panMasked,
        "processingCode": "000000",  # purchase
        "amount": response.amount,
        "currency": "985",  # PLN
        "responseCode": response.responseCode,
        "authCode": response.authCode,
        "orderId": order_id,
    }
    entry_hash = calculate_hash(entry_data, prev_hash)
    return TransactionLog(**entry_data, prevHash=prev_hash, entryHash=entry_hash)


def verify_chain(entries: list[TransactionLog]) -> bool:
    """True if no entry was changed, deleted or moved."""
    expected_prev_hash = GENESIS_HASH
    for entry in entries:
        if entry.prevHash != expected_prev_hash:
            return False

        entry_data = entry.model_dump()
        del entry_data["prevHash"]
        del entry_data["entryHash"]
        if calculate_hash(entry_data, entry.prevHash) != entry.entryHash:
            return False

        expected_prev_hash = entry.entryHash
    return True