"""The two Paystack calls the portal needs: start a checkout, and check how it ended.

Amounts go to Paystack in the currency's smallest unit (cents), so KES 1,500 is 150000."""
import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

API = "https://api.paystack.co"


class PaystackError(Exception):
    pass


def enabled():
    return bool(settings.PAYSTACK_SECRET_KEY and settings.PAYSTACK_PUBLIC_KEY)


def _call(method, path, payload=None):
    req = urllib.request.Request(
        API + path, method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        try:
            data = json.loads(exc.read())
        except ValueError:
            data = {}
        raise PaystackError(data.get("message") or f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise PaystackError(f"Paystack could not be reached: {exc}") from exc
    if not data.get("status"):
        raise PaystackError(data.get("message") or "Paystack said no")
    return data["data"]


def initialize(*, email, amount, currency, reference, callback_url, metadata=None):
    """Returns the hosted checkout URL to send the client to."""
    data = _call("POST", "/transaction/initialize", {
        "email": email,
        "amount": int(amount * 100),
        "currency": currency,
        "reference": reference,
        "callback_url": callback_url,
        "metadata": metadata or {},
    })
    return data["authorization_url"]


def verify(reference):
    return _call("GET", f"/transaction/verify/{reference}")


def valid_signature(body: bytes, signature: str) -> bool:
    expected = hmac.new(settings.PAYSTACK_SECRET_KEY.encode(), body, hashlib.sha512).hexdigest()
    return bool(signature) and hmac.compare_digest(expected, signature.lower())
