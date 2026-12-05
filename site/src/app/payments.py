"""Talks to our payments-api service (server to server).

The card details are passed straight through to payments-api: this module never
saves or logs them. The shared key (PAYMENTS_API_KEY) proves to payments-api that
the request comes from our store.
"""
import http.client
import json
import os
from urllib.parse import urlsplit

from src.app.net import tls_context

TIMEOUT_SECONDS = 30


class PaymentUnavailable(Exception):
    """payments-api could not be reached (not the customer's fault)."""


def api_url() -> str:
    return os.environ.get("PAYMENTS_API_URL", "http://127.0.0.1:8001").rstrip("/")


def open_connection():
    """Connect to payments-api. Only http:// and https:// are allowed (no file:// etc.)."""
    url = urlsplit(api_url())
    if not url.hostname:
        raise PaymentUnavailable("PAYMENTS_API_URL has no host")
    if url.scheme == "https":
        return http.client.HTTPSConnection(url.hostname, url.port, timeout=TIMEOUT_SECONDS, context=tls_context()), url.path
    if url.scheme == "http":
        return http.client.HTTPConnection(url.hostname, url.port, timeout=TIMEOUT_SECONDS), url.path
    raise PaymentUnavailable("PAYMENTS_API_URL must start with http:// or https://")


def charge(order_id: str, amount: int, card: dict) -> tuple[int, dict]:
    """Send one payment to payments-api. Returns (HTTP status, response body)."""
    body = {
        "orderId": order_id,
        "amount": amount,  # from the saved order, never from the browser
        "currency": "PLN",
        "cardNumber": card["cardNumber"],
        "expiryMonth": card["expiryMonth"],
        "expiryYear": card["expiryYear"],
        "cvv": card["cvv"],
    }
    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": os.environ.get("PAYMENTS_API_KEY", ""),
    }
    conn, base_path = open_connection()
    try:
        conn.request("POST", base_path + "/payments", json.dumps(body), headers)
        response = conn.getresponse()
        data = response.read(65536)
    except (OSError, http.client.HTTPException) as error:  # includes timeouts
        raise PaymentUnavailable(type(error).__name__) from None
    finally:
        conn.close()
    try:
        return response.status, json.loads(data) if data else {}
    except ValueError:
        return response.status, {}
