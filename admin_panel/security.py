"""Sign-in protection: lockout after repeated failures, and authenticator-app codes
(TOTP, RFC 6238) for staff accounts."""
import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote

from django import forms
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver
from django.utils import timezone

from .models import LoginAttempt

WINDOW = timedelta(minutes=15)
MAX_FAILURES_PER_USER = 5
MAX_FAILURES_PER_IP = 20
KEEP_ATTEMPTS = timedelta(days=90)
LOCKED_MESSAGE = "Too many failed attempts. Wait 15 minutes and try again."
ISSUER = "mandieka.co.ke"


# ---------------------------------------------------------------------------
# Lockout
# ---------------------------------------------------------------------------

def client_ip(request):
    return request.META.get("REMOTE_ADDR") or None if request is not None else None


def record(request, username, succeeded, step="password"):
    LoginAttempt.objects.create(username=(username or "").strip().lower()[:150], ip=client_ip(request),
                                succeeded=succeeded, step=step)
    LoginAttempt.objects.filter(created_at__lt=timezone.now() - KEEP_ATTEMPTS).delete()


def locked_out(request, username):
    """Too many failures for this account (since its last good sign-in) or from this address."""
    since = timezone.now() - WINDOW
    username = (username or "").strip().lower()
    if username:
        last_ok = (LoginAttempt.objects.filter(username=username, succeeded=True)
                   .values_list("created_at", flat=True).first())
        failures = LoginAttempt.objects.filter(username=username, succeeded=False,
                                               created_at__gt=max(since, last_ok) if last_ok else since)
        if failures.count() >= MAX_FAILURES_PER_USER:
            return True
    ip = client_ip(request)
    return bool(ip) and LoginAttempt.objects.filter(ip=ip, succeeded=False, created_at__gt=since).count() >= MAX_FAILURES_PER_IP


class ThrottledLoginMixin:
    """For AuthenticationForm subclasses: refuse to check the password while locked out."""

    def clean(self):
        if locked_out(self.request, self.cleaned_data.get("username")):
            raise forms.ValidationError(LOCKED_MESSAGE, code="locked")
        return super().clean()


@receiver(user_login_failed)
def _on_failure(sender, credentials, request=None, **kwargs):
    record(request, credentials.get("username"), False)


@receiver(user_logged_in)
def _on_success(sender, request, user, **kwargs):
    record(request, user.get_username(), True)


# ---------------------------------------------------------------------------
# Authenticator codes
# ---------------------------------------------------------------------------

def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp(secret, step):
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def matching_step(secret, code, after=0):
    """The 30-second window `code` belongs to (allowing one either side for clock drift), or None."""
    code = re.sub(r"\s", "", code or "")
    if not re.fullmatch(r"\d{6}", code):
        return None
    now = int(time.time()) // 30
    for step in (now - 1, now, now + 1):
        if step > after and hmac.compare_digest(totp(secret, step), code):
            return step
    return None


def _hash(code):
    return hashlib.sha256(re.sub(r"[\s-]", "", code or "").lower().encode()).hexdigest()


def new_recovery_codes(device, count=8):
    codes = ["-".join(secrets.token_hex(2) for _ in range(3)) for _ in range(count)]
    device.recovery_codes = [_hash(c) for c in codes]
    device.save(update_fields=["recovery_codes"])
    return codes


def check_code(device, code):
    """Accept a fresh authenticator code or an unused recovery code (which is then used up)."""
    step = matching_step(device.secret, code, after=device.last_step)
    if step:
        device.last_step = step
        device.save(update_fields=["last_step"])
        return True
    hashed = _hash(code)
    if code and hashed in device.recovery_codes:
        device.recovery_codes = [h for h in device.recovery_codes if h != hashed]
        device.save(update_fields=["recovery_codes"])
        return True
    return False


def setup_uri(secret, username):
    label = quote(f"{ISSUER}:{username}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}&digits=6&period=30"


def qr_svg(text):
    """An inline SVG QR code, or "" if the qrcode package isn't installed (the key still works)."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return ""
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    return img.to_string(encoding="unicode")
