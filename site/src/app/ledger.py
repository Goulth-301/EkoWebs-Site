"""Tamper-evident order ledger (a keyed hash chain).

Every order event adds one entry. Each entry's hash is an HMAC (secret key kept on the
server) over: its position, the previous entry's hash, and a record of the event.
So changing, deleting, inserting or re-ordering anything breaks the chain, and someone
who can write to the database but does not know the key cannot repair it.

The record holds only an order id and a digest of the order, never names or emails.
This module is pure (no database, no network) so it is easy to test.
"""
import hashlib
import hmac
import json

GENESIS = "0" * 64


def canonical(value) -> str:
    """One exact text form of a value, so the same data always gives the same hash."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def order_digest(order: dict) -> str:
    return hashlib.sha256(canonical(order).encode()).hexdigest()


def entry_hash(secret: str, seq: int, prev_hash: str, record: dict) -> str:
    message = f"{seq}|{prev_hash}|{canonical(record)}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def make_record(order: dict, event: str, at: str) -> dict:
    return {"orderId": order["id"], "event": event, "orderDigest": order_digest(order), "at": at}


def make_entry(secret: str, prev_seq: int, prev_hash: str, record: dict) -> dict:
    seq = prev_seq + 1
    return {"seq": seq, "prevHash": prev_hash, "record": record,
            "hash": entry_hash(secret, seq, prev_hash, record)}


def verify(secret: str, entries: list[dict], orders: dict[str, dict],
           head: dict | None = None) -> dict:
    """Check the whole ledger. Returns {"ok", "entries", "problems", "head"}."""
    problems: list[str] = []
    expected_seq, previous = 1, GENESIS
    latest: dict[str, str] = {}
    last = None
    for entry in sorted(entries, key=lambda item: item.get("seq", 0)):
        seq = entry.get("seq")
        if seq != expected_seq:
            problems.append(f"Entry {expected_seq} is missing or out of order (found {seq}).")
        if entry.get("prevHash") != previous:
            problems.append(f"Entry {seq}: the link to the previous entry is broken.")
        recomputed = entry_hash(secret, seq, entry.get("prevHash", ""), entry.get("record", {}))
        if not hmac.compare_digest(recomputed, str(entry.get("hash", ""))):
            problems.append(f"Entry {seq}: its content was changed.")
        record = entry.get("record", {})
        latest[record.get("orderId", "?")] = record.get("orderDigest", "")
        previous, expected_seq, last = entry.get("hash", ""), (seq or 0) + 1, entry
    for order_id, order in orders.items():
        if order_id not in latest:
            problems.append(f"Order {order_id} has no ledger entry.")
        elif order_digest(order) != latest[order_id]:
            problems.append(f"Order {order_id} was modified after it was recorded.")
    for order_id in latest:
        if order_id not in orders:
            problems.append(f"Order {order_id} is in the ledger but was deleted.")
    if head is not None:
        if last is None or head.get("seq") != last.get("seq") or head.get("hash") != last.get("hash"):
            problems.append("The end of the ledger does not match the recorded head "
                            "(entries may have been removed from the end).")
    return {"ok": not problems, "entries": len(entries), "problems": problems,
            "head": {"seq": last.get("seq"), "hash": last.get("hash")} if last else None}
