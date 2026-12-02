from django.conf import settings
from django.db import models


class LoginAttempt(models.Model):
    """One sign-in try on the admin panel or client portal; failures drive the lockout."""

    STEP_CHOICES = [("password", "Password"), ("code", "Two-factor code")]

    username = models.CharField(max_length=150, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    succeeded = models.BooleanField(default=False)
    step = models.CharField(max_length=10, choices=STEP_CHOICES, default="password")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.username} {'ok' if self.succeeded else 'failed'} {self.created_at:%Y-%m-%d %H:%M}"


class TwoFactor(models.Model):
    """An authenticator app linked to a staff account. Only confirmed setups are saved."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="two_factor")
    secret = models.CharField(max_length=64)
    # The last 30-second window a code was accepted for, so a code can't be used twice.
    last_step = models.BigIntegerField(default=0)
    recovery_codes = models.JSONField(default=list, help_text="SHA-256 hashes of the unused recovery codes.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Two-factor for {self.user}"
