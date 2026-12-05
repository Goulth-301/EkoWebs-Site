"""Talks to our payments-api service (server to server).

The card details are passed straight through to payments-api: this module never
saves or logs them. The shared key (PAYMENTS_API_KEY) proves to payments-api that
the request comes from our store.
"""
import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlparse

TIMEOUT_SECONDS = 30


class PaymentUnavailable(Exception):
    """payments-api could not be reached (not the customer's fault)."""


def api_url() -> str:
    return os.environ.get("PAYMENTS_API_URL", "http://127.0.0.1:8001").rstrip("/")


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
    url = api_url() + "/payments"
    if urlparse(url).scheme not in ("http", "https"):  # never file:// or other schemes
        raise PaymentUnavailable("BadUrl")
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Api-Key": os.environ.get("PAYMENTS_API_KEY", ""),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310 - scheme checked above
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:  # payments-api answered with 4xx/5xx
        try:
            return error.code, json.loads(error.read())
        except ValueError:
            return error.code, {}
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise PaymentUnavailable(type(error).__name__) from None
