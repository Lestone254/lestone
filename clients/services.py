"""What happens when a client or you act on a project: the record changes, the audit
trail gets a line, and the other side gets an email. Views call these; they don't
duplicate the rules."""
import logging
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from . import paystack
from .models import Activity, Agreement, AgreementTemplate, Milestone, Payment

logger = logging.getLogger(__name__)
User = get_user_model()


def business_context():
    return {
        "business_name": settings.BUSINESS_NAME,
        "business_location": settings.BUSINESS_LOCATION,
        "business_email": settings.CONTACT_EMAIL,
        "payment_instructions": settings.PAYMENT_INSTRUCTIONS,
    }


def site_link(path):
    return settings.SITE_URL.rstrip("/") + path


def log(project, actor, text):
    Activity.objects.create(project=project, actor=actor if getattr(actor, "pk", None) else None, text=text[:300])


def send_mail(subject, body, to, reply_to=None):
    """Send an email; a failure is logged, never shown to the person who clicked."""
    try:
        EmailMessage(subject=subject, body=body, from_email=settings.DEFAULT_FROM_EMAIL,
                     to=to, reply_to=reply_to or [settings.CONTACT_EMAIL]).send()
        return True
    except Exception:
        logger.exception("Email %r to %s could not be sent", subject, to)
        return False


def notify_client(client, subject, text, path=None):
    link = f"\n\nOpen your client portal: {site_link(path or reverse('portal:dashboard'))}" if path is not False else ""
    body = f"Hi {client.name},\n\n{text}{link}\n\n— {settings.BUSINESS_NAME}\n{settings.SITE_URL}"
    return send_mail(f"{subject} — {settings.BUSINESS_NAME}", body, [client.email])


def notify_me(subject, text, path=None, reply_to=None):
    link = f"\n\n{site_link(path)}" if path else ""
    return send_mail(f"[Client portal] {subject}", f"{text}{link}", [settings.CONTACT_EMAIL], reply_to=reply_to)


def fill_placeholders(text, client, project=None, **extra):
    values = {
        "client_name": client.name,
        "client_company": client.company or client.name,
        "client_email": client.email,
        "project": project.title if project else "",
        "date": timezone.localdate().strftime("%d %B %Y"),
        "provider": settings.BUSINESS_NAME,
        "provider_email": settings.CONTACT_EMAIL,
        "amount": "",
        "extra_days": "",
        "details": "",
    }
    values.update({k: str(v) for k, v in extra.items()})
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


# ---------------------------------------------------------------------------
# Invites
# ---------------------------------------------------------------------------

def invite_link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return site_link(reverse("portal:welcome", args=[uid, default_token_generator.make_token(user)]))


def send_invite(client):
    """Make sure the client has a sign-in account, then email them a link to choose a password."""
    user = client.user
    if user is None:
        user = User.objects.filter(username__iexact=client.email).first()
        if user is None:
            user = User(username=client.email.lower(), email=client.email.lower(),
                        first_name=client.name.split(" ")[0][:150])
            user.set_unusable_password()
            user.save()
        if user.is_staff:
            raise ValueError("That email belongs to a staff account; use a different email for the client.")
        client.user = user
    client.invited_at = timezone.now()
    client.save(update_fields=["user", "invited_at"])
    first_time = not user.has_usable_password()
    text = (
        ("You've been invited to your client portal with " if first_time else "Here is a fresh sign-in link for your client portal with ")
        + f"{settings.BUSINESS_NAME}. It's where you'll follow milestones, sign agreements, pay invoices, "
        "share files and message me about your project.\n\n"
        f"Choose your password here (the link works for 7 days):\n{invite_link(user)}\n\n"
        f"After that, sign in at {site_link(reverse('portal:login'))} with {user.email}."
    )
    return notify_client(client, "Your client portal", text, path=False)


# ---------------------------------------------------------------------------
# Proposals, milestones, change requests
# ---------------------------------------------------------------------------

def send_proposal(project, actor):
    project.proposal_sent_at = timezone.now()
    project.reminders_sent = 0
    project.save(update_fields=["proposal_sent_at", "reminders_sent"])
    log(project, actor, "Proposal sent to the client")
    total = f"{project.currency} {project.total:,.2f}"
    notify_client(project.client, f"Proposal: {project.title}",
                  f"Your proposal for “{project.title}” is ready ({total} across "
                  f"{project.milestones.count()} milestones). You can read it and accept it in your portal.",
                  reverse("portal:project", args=[project.pk]))


def accept_proposal(project, name, ip, user):
    project.status = "active"
    project.accepted_at = timezone.now()
    project.accepted_name = name
    project.accepted_ip = ip
    project.start_date = project.start_date or timezone.localdate()
    project.save()
    log(project, user, f"Proposal accepted by {name}")
    notify_me(f"Proposal accepted: {project.title}",
              f"{name} ({project.client}) accepted the proposal for “{project.title}”.",
              reverse("admin_panel:client_project", args=[project.pk]))


def submit_milestone(milestone, actor):
    milestone.status = "submitted"
    milestone.submitted_at = timezone.now()
    milestone.reminders_sent = 0
    milestone.save(update_fields=["status", "submitted_at", "reminders_sent"])
    project = milestone.project
    log(project, actor, f"Milestone “{milestone.title}” sent for sign-off")
    notify_client(project.client, f"Ready for sign-off: {milestone.title}",
                  f"The milestone “{milestone.title}” on “{project.title}” is ready. Please review it and "
                  "either approve it or ask for changes.",
                  reverse("portal:project", args=[project.pk]) + "#milestones")


def approve_milestone(milestone, name, user):
    milestone.status = "approved"
    milestone.approved_at = timezone.now()
    milestone.approved_by_name = name
    milestone.save(update_fields=["status", "approved_at", "approved_by_name"])
    project = milestone.project
    log(project, user, f"Milestone “{milestone.title}” approved by {name}")
    notify_me(f"Milestone approved: {milestone.title}",
              f"{name} approved “{milestone.title}” on “{project.title}”.",
              reverse("admin_panel:client_project", args=[project.pk]))


def request_revision(milestone, note, user):
    from .models import Comment

    milestone.status = "revision"
    milestone.save(update_fields=["status"])
    project = milestone.project
    Comment.objects.create(project=project, milestone=milestone, author=user,
                           body=f"Changes requested on “{milestone.title}”:\n\n{note}")
    log(project, user, f"Changes requested on milestone “{milestone.title}”")
    notify_me(f"Changes requested: {milestone.title}",
              f"{project.client} asked for changes on “{milestone.title}”:\n\n{note}",
              reverse("admin_panel:client_project", args=[project.pk]))


def quote_change_request(cr, amount, extra_days, note, actor):
    cr.quote_amount = amount
    cr.extra_days = extra_days
    cr.quote_note = note
    cr.status = "quoted"
    cr.quoted_at = timezone.now()
    cr.save()
    project = cr.project
    log(project, actor, f"Change request “{cr.title}” quoted at {project.currency} {amount:,.2f}")
    notify_client(project.client, f"Quote for your change request: {cr.title}",
                  f"I've quoted your change request “{cr.title}”: {project.currency} {amount:,.2f}"
                  + (f" and {extra_days} more days" if extra_days else "") + ". You can approve or decline it in your portal.",
                  reverse("portal:project", args=[project.pk]) + "#changes")


@transaction.atomic
def approve_change_request(cr, name, ip, user_agent, user):
    """The client's approval is their signature on an extension agreement, which is created already signed."""
    project = cr.project
    client = project.client
    cr.status = "approved"
    cr.decided_at = timezone.now()
    cr.save(update_fields=["status", "decided_at"])

    new_due = None
    if project.due_date and cr.extra_days:
        new_due = project.due_date + timedelta(days=cr.extra_days)
        project.due_date = new_due
        project.save(update_fields=["due_date"])
    last = project.milestones.order_by("-order").values_list("order", flat=True).first() or 0
    Milestone.objects.create(project=project, change_request=cr, title=cr.title, description=cr.description,
                             amount=cr.quote_amount or Decimal("0"), due_date=new_due, order=last + 1)

    template = AgreementTemplate.objects.filter(kind="extension").first()
    details = f"{cr.title}\n\n{cr.description}" + (f"\n\nNotes: {cr.quote_note}" if cr.quote_note else "")
    amount = f"{project.currency} {(cr.quote_amount or 0):,.2f}"
    body = fill_placeholders(template.body if template else EXTENSION_FALLBACK, client, project,
                             amount=amount, extra_days=cr.extra_days, details=details)
    agreement = Agreement.objects.create(client=client, project=project, change_request=cr, kind="extension",
                                         title=f"Extension: {cr.title}", body=body, status="sent",
                                         sent_at=timezone.now())
    sign_agreement(agreement, name, ip, user_agent, user, notify=False)
    log(project, user, f"Change request “{cr.title}” approved by {name} ({amount})")
    notify_me(f"Change request approved: {cr.title}",
              f"{name} approved “{cr.title}” for {amount}. A milestone was added and the extension agreement is signed.",
              reverse("admin_panel:client_project", args=[project.pk]))
    return agreement


EXTENSION_FALLBACK = (
    "# Project extension\n\n{client_company} and {provider} agree to extend “{project}” as follows.\n\n"
    "{details}\n\nAdditional fee: {amount}\n\nAdditional time: {extra_days} days\n\n"
    "All other terms of the original agreement stay the same."
)


# ---------------------------------------------------------------------------
# Agreements
# ---------------------------------------------------------------------------

def send_agreement(agreement, actor):
    agreement.status = "sent"
    agreement.sent_at = timezone.now()
    agreement.save(update_fields=["status", "sent_at"])
    if agreement.project:
        log(agreement.project, actor, f"Agreement “{agreement.title}” sent for signature")
    notify_client(agreement.client, f"Please sign: {agreement.title}",
                  f"“{agreement.title}” is ready for you to read and sign in your portal.",
                  reverse("portal:agreement", args=[agreement.pk]))


def sign_agreement(agreement, name, ip, user_agent, user, notify=True):
    agreement.status = "signed"
    agreement.signed_at = timezone.now()
    agreement.signer_name = name
    agreement.signer_email = getattr(user, "email", "") or agreement.client.email
    agreement.signer_ip = ip
    agreement.signer_user_agent = (user_agent or "")[:300]
    agreement.body_hash = agreement.compute_hash()
    agreement.save()
    if agreement.project:
        log(agreement.project, user, f"Agreement “{agreement.title}” signed by {name}")
    record = (
        f"Agreement: {agreement.title}\nSigned by: {name} <{agreement.signer_email}>\n"
        f"Signed at: {timezone.localtime(agreement.signed_at):%d %B %Y, %H:%M} (Nairobi time)\n"
        f"IP address: {ip}\nDocument fingerprint (SHA-256): {agreement.body_hash}\n\n"
        f"----------------------------------------\n\n{agreement.body}"
    )
    notify_client(agreement.client, f"Signed: {agreement.title}",
                  f"Thank you for signing. Your copy is below and stays in your portal.\n\n{record}",
                  reverse("portal:agreement", args=[agreement.pk]))
    if notify:
        notify_me(f"Agreement signed: {agreement.title}", record,
                  reverse("admin_panel:agreement_edit", args=[agreement.pk]))


# ---------------------------------------------------------------------------
# Invoices and payments
# ---------------------------------------------------------------------------

def send_invoice(invoice, actor):
    invoice.status = "sent"
    invoice.issued_at = timezone.now()
    invoice.save(update_fields=["status", "issued_at"])
    project = invoice.project
    log(project, actor, f"Invoice {invoice.number} sent ({invoice.currency} {invoice.amount:,.2f})")
    due = f", due {invoice.due_date:%d %B %Y}" if invoice.due_date else ""
    notify_client(project.client, f"Invoice {invoice.number}",
                  f"Invoice {invoice.number} for “{invoice.title}” is {invoice.currency} {invoice.amount:,.2f}{due}. "
                  "You can view and pay it in your portal.",
                  reverse("portal:invoice", args=[invoice.pk]))


def mark_paid(invoice, payment, actor=None):
    invoice.status = "paid"
    invoice.paid_at = payment.paid_at or timezone.now()
    invoice.save(update_fields=["status", "paid_at"])
    project = invoice.project
    log(project, actor, f"Invoice {invoice.number} paid ({payment.get_method_display()}, {payment.reference})")
    receipt = (f"Payment received for invoice {invoice.number} — {invoice.title}.\n\n"
               f"Amount: {payment.currency} {payment.amount:,.2f}\nMethod: {payment.get_method_display()}\n"
               f"Reference: {payment.reference}\nDate: {timezone.localtime(invoice.paid_at):%d %B %Y, %H:%M}\n\n"
               "Thank you!")
    notify_client(project.client, f"Receipt for {invoice.number}", receipt, reverse("portal:invoice", args=[invoice.pk]))
    notify_me(f"Paid: {invoice.number} ({payment.currency} {payment.amount:,.2f})",
              f"{project.client} paid {invoice.number} for “{project.title}”. Reference {payment.reference}.",
              reverse("admin_panel:client_project", args=[project.pk]))


def record_manual_payment(invoice, method, reference, actor):
    payment = Payment.objects.create(invoice=invoice, method=method,
                                     reference=reference or f"MAN-{uuid.uuid4().hex[:10].upper()}",
                                     amount=invoice.amount, currency=invoice.currency, status="success",
                                     paid_at=timezone.now(), recorded_by=actor)
    mark_paid(invoice, payment, actor)
    return payment


def start_paystack(invoice, callback_url):
    payment = Payment.objects.create(invoice=invoice, method="paystack",
                                     reference=f"MND-{invoice.pk}-{uuid.uuid4().hex[:10].upper()}",
                                     amount=invoice.amount, currency=invoice.currency)
    try:
        url = paystack.initialize(email=invoice.client.email, amount=invoice.amount, currency=invoice.currency,
                                  reference=payment.reference, callback_url=callback_url,
                                  metadata={"invoice": invoice.number})
    except paystack.PaystackError:
        payment.status = "failed"
        payment.save(update_fields=["status"])
        raise
    return url


def finish_paystack(reference):
    """Check a Paystack payment with Paystack itself and settle the invoice. Safe to call twice
    (the redirect back and the webhook both call it)."""
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("invoice").filter(
            reference=reference, method="paystack").first()
        if payment is None or payment.status == "success":
            return payment
        data = paystack.verify(reference)
        payment.gateway_response = data
        payment.channel = (data.get("channel") or "")[:40]
        expected = int(payment.amount * 100)
        if (data.get("status") == "success" and int(data.get("amount") or 0) == expected
                and (data.get("currency") or "").upper() == payment.currency.upper()):
            payment.status = "success"
            payment.paid_at = timezone.now()
            payment.save()
            if payment.invoice.status != "paid":
                mark_paid(payment.invoice, payment)
        else:
            if data.get("status") in ("failed", "abandoned", "reversed") or data.get("status") == "success":
                payment.status = "failed"
                if data.get("status") == "success":
                    logger.error("Paystack %s: amount/currency mismatch %s", reference, data)
            payment.save()
        return payment
