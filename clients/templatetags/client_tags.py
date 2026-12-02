from django import template
from django.utils.html import format_html

register = template.Library()

TONES = {
    # projects
    "proposal": "purple", "active": "blue", "on_hold": "amber", "completed": "green", "cancelled": "gray",
    # milestones
    "pending": "gray", "in_progress": "blue", "submitted": "orange", "revision": "red", "approved": "green",
    # invoices
    "draft": "gray", "sent": "orange", "paid": "green",
    # agreements
    "signed": "green", "declined": "red", "void": "gray",
    # change requests
    "requested": "orange", "quoted": "purple", "withdrawn": "gray",
    # leads
    "new": "red", "contacted": "blue", "converted": "green",
}


@register.simple_tag
def status_badge(obj):
    """A coloured badge for any model with a `status` field and choices."""
    tone = TONES.get(obj.status, "gray")
    label = obj.get_status_display()
    if getattr(obj, "is_overdue", False):
        tone, label = "red", "Overdue"
    return format_html('<span class="badge tone-{}">{}</span>', tone, label)


@register.filter
def money(amount, currency="KES"):
    if amount in (None, ""):
        return "—"
    return f"{currency} {amount:,.2f}"


@register.filter
def filesize(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
