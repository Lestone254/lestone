import hashlib
import os
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class PrivateStorage(FileSystemStorage):
    """Client files live outside the web root and are only served through a permission-checked view.

    The folder is read from settings on use, not once at startup, so tests can point it elsewhere."""

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)


def private_storage():
    return PrivateStorage()


def project_file_path(instance, filename):
    name, ext = os.path.splitext(filename)
    return f"projects/{instance.project_id}/{uuid.uuid4().hex[:12]}{ext.lower()}"


class Client(models.Model):
    """Someone you work for. They sign in to the portal with `user` once they accept the invite."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="client")
    name = models.CharField("Contact name", max_length=120)
    email = models.EmailField(unique=True)
    company = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    notes = models.TextField(blank=True, help_text="Private notes. The client never sees these.")
    invited_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.company})" if self.company else self.name

    @property
    def has_logged_in(self):
        return bool(self.user and self.user.last_login)


class Lead(models.Model):
    """A "Start a project" enquiry from the public intake form."""

    SERVICE_CHOICES = [
        ("software", "Web or mobile software"),
        ("data", "Data analytics or dashboards"),
        ("data_eng", "Data engineering or pipelines"),
        ("engineering", "Industrial engineering or process improvement"),
        ("other", "Something else"),
    ]
    BUDGET_CHOICES = [
        ("lt50", "Under KES 50,000"),
        ("50_150", "KES 50,000 – 150,000"),
        ("150_500", "KES 150,000 – 500,000"),
        ("gt500", "Over KES 500,000"),
        ("unsure", "Not sure yet"),
    ]
    TIMELINE_CHOICES = [
        ("asap", "As soon as possible"),
        ("1m", "Within a month"),
        ("3m", "In 1–3 months"),
        ("flex", "Flexible"),
    ]
    STATUS_CHOICES = [
        ("new", "New"),
        ("contacted", "Contacted"),
        ("converted", "Became a client"),
        ("declined", "Declined"),
    ]

    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    company = models.CharField(max_length=160, blank=True)
    service = models.CharField(max_length=20, choices=SERVICE_CHOICES)
    budget = models.CharField(max_length=20, choices=BUDGET_CHOICES)
    timeline = models.CharField(max_length=20, choices=TIMELINE_CHOICES)
    brief = models.TextField("What do you need?")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="new")
    client = models.ForeignKey(Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="leads")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} — {self.get_service_display()}"


class ClientProject(models.Model):
    """A piece of paid work for a client. It starts as a proposal the client accepts."""

    STATUS_CHOICES = [
        ("proposal", "Proposal"),
        ("active", "In progress"),
        ("on_hold", "On hold"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="projects")
    title = models.CharField(max_length=160)
    summary = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="proposal")
    proposal = models.TextField("Scope and terms", blank=True,
                                help_text="Shown to the client with the milestones when you send the proposal. Markdown works.")
    proposal_sent_at = models.DateTimeField(null=True, blank=True)
    proposal_valid_until = models.DateField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_name = models.CharField(max_length=160, blank=True)
    accepted_ip = models.GenericIPAddressField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="KES")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reminders_sent = models.PositiveSmallIntegerField(default=0, editable=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def total(self):
        return self.milestones.aggregate(s=Sum("amount"))["s"] or Decimal("0")

    @property
    def paid(self):
        return self.invoices.filter(status="paid").aggregate(s=Sum("amount"))["s"] or Decimal("0")

    @property
    def balance(self):
        return self.total - self.paid

    @property
    def progress(self):
        milestones = list(self.milestones.all())
        if not milestones:
            return 0
        return round(100 * sum(m.status == "approved" for m in milestones) / len(milestones))

    @property
    def awaiting_acceptance(self):
        return self.status == "proposal" and self.proposal_sent_at is not None


class ChangeRequest(models.Model):
    """Extra work or more time, asked for by the client. Approving a quote creates a signed extension."""

    STATUS_CHOICES = [
        ("requested", "Waiting for a quote"),
        ("quoted", "Quoted"),
        ("approved", "Approved"),
        ("declined", "Declined"),
        ("withdrawn", "Withdrawn"),
    ]

    project = models.ForeignKey(ClientProject, on_delete=models.CASCADE, related_name="change_requests")
    title = models.CharField(max_length=160)
    description = models.TextField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="requested")
    quote_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    extra_days = models.PositiveIntegerField(default=0, help_text="How many days this adds to the deadline.")
    quote_note = models.TextField(blank=True)
    quoted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Milestone(models.Model):
    STATUS_CHOICES = [
        ("pending", "Not started"),
        ("in_progress", "In progress"),
        ("submitted", "Ready for your sign-off"),
        ("revision", "Changes requested"),
        ("approved", "Approved"),
    ]

    project = models.ForeignKey(ClientProject, on_delete=models.CASCADE, related_name="milestones")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    due_date = models.DateField(null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by_name = models.CharField(max_length=160, blank=True)
    reminders_sent = models.PositiveSmallIntegerField(default=0, editable=False)
    change_request = models.ForeignKey(ChangeRequest, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="milestones")

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return bool(self.due_date and self.status != "approved" and self.due_date < timezone.localdate())


class ProjectFile(models.Model):
    project = models.ForeignKey(ClientProject, on_delete=models.CASCADE, related_name="files")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL, related_name="files")
    file = models.FileField(upload_to=project_file_path, storage=private_storage)
    name = models.CharField(max_length=200)
    size = models.PositiveBigIntegerField(default=0)
    note = models.CharField(max_length=300, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @property
    def from_client(self):
        return bool(self.uploaded_by and not self.uploaded_by.is_staff)


class Comment(models.Model):
    project = models.ForeignKey(ClientProject, on_delete=models.CASCADE, related_name="comments")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    @property
    def from_client(self):
        return bool(self.author and not self.author.is_staff)


class Invoice(models.Model):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("sent", "Awaiting payment"),
        ("paid", "Paid"),
        ("cancelled", "Cancelled"),
    ]

    project = models.ForeignKey(ClientProject, on_delete=models.CASCADE, related_name="invoices")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices")
    number = models.CharField(max_length=20, unique=True, blank=True)
    title = models.CharField(max_length=160)
    notes = models.TextField(blank=True, help_text="Shown on the invoice, e.g. what it covers.")
    amount = models.DecimalField(max_digits=12, decimal_places=2,
                                 validators=[MinValueValidator(Decimal("1"))])
    currency = models.CharField(max_length=3, default="KES")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    issued_at = models.DateTimeField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    reminders_sent = models.PositiveSmallIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.number} — {self.title}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.number:
            self.number = f"INV-{self.created_at:%Y}-{self.pk:04d}"
            super().save(update_fields=["number"])

    @property
    def client(self):
        return self.project.client

    @property
    def is_overdue(self):
        return bool(self.status == "sent" and self.due_date and self.due_date < timezone.localdate())


class Payment(models.Model):
    METHOD_CHOICES = [
        ("paystack", "Paystack (card / M-Pesa online)"),
        ("mpesa", "M-Pesa"),
        ("bank", "Bank transfer"),
        ("cash", "Cash"),
        ("other", "Other"),
    ]
    STATUS_CHOICES = [("pending", "Pending"), ("success", "Successful"), ("failed", "Failed")]

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    reference = models.CharField(max_length=100, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="KES")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    channel = models.CharField(max_length=40, blank=True)
    gateway_response = models.JSONField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.reference


class AgreementTemplate(models.Model):
    """Reusable wording. Placeholders like {client_name} are filled in when you create an agreement."""

    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=20, choices=[("service", "Service agreement"), ("nda", "Non-disclosure agreement"),
                                                    ("extension", "Extension / change order"), ("sow", "Statement of work"),
                                                    ("other", "Other")])
    body = models.TextField(help_text="Markdown. Placeholders: {client_name} {client_company} {client_email} "
                                      "{project} {date} {provider} {provider_email} {amount} {extra_days} {details}")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Agreement(models.Model):
    KIND_CHOICES = AgreementTemplate._meta.get_field("kind").choices
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("sent", "Waiting for signature"),
        ("signed", "Signed"),
        ("declined", "Declined"),
        ("void", "Cancelled"),
    ]

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="agreements")
    project = models.ForeignKey(ClientProject, null=True, blank=True, on_delete=models.SET_NULL, related_name="agreements")
    change_request = models.OneToOneField(ChangeRequest, null=True, blank=True, on_delete=models.SET_NULL,
                                          related_name="agreement")
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default="service")
    title = models.CharField(max_length=160)
    body = models.TextField(help_text="Markdown. It can't be changed once the agreement is sent.")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    sent_at = models.DateTimeField(null=True, blank=True)
    signed_at = models.DateTimeField(null=True, blank=True)
    signer_name = models.CharField(max_length=160, blank=True)
    signer_email = models.EmailField(blank=True)
    signer_ip = models.GenericIPAddressField(null=True, blank=True)
    signer_user_agent = models.CharField(max_length=300, blank=True)
    body_hash = models.CharField(max_length=64, blank=True,
                                 help_text="SHA-256 of the exact text that was signed.")
    reminders_sent = models.PositiveSmallIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def compute_hash(self):
        return hashlib.sha256(self.body.encode("utf-8")).hexdigest()

    @property
    def is_intact(self):
        """True when the stored text still matches what was signed."""
        return bool(self.body_hash) and self.body_hash == self.compute_hash()

    @property
    def editable(self):
        return self.status == "draft"


class Review(models.Model):
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="reviews")
    project = models.OneToOneField(ClientProject, null=True, blank=True, on_delete=models.SET_NULL, related_name="review")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=120, blank=True)
    body = models.TextField("Your review")
    display_name = models.CharField("Name to show", max_length=120)
    role = models.CharField("Role and company", max_length=160, blank=True, help_text="e.g. Founder, Acme Ltd")
    allow_publish = models.BooleanField("Show this review on mandieka.co.ke", default=True)
    is_approved = models.BooleanField(default=False, help_text="Approved reviews that allow publishing show on the home page.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.display_name} — {self.rating}/5"

    @property
    def stars(self):
        return "★" * self.rating + "☆" * (5 - self.rating)


class Activity(models.Model):
    """The project's audit trail: who did what, and when."""

    project = models.ForeignKey(ClientProject, on_delete=models.CASCADE, related_name="activity")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    text = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "activity"

    def __str__(self):
        return self.text
