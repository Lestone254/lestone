"""The daily run: nudges for unpaid invoices and unsigned agreements, milestones that
approve themselves after the sign-off window, and proposals about to lapse.

Each record counts the reminders it has had, so running this twice in a day, or
missing a day, never sends a duplicate or skips one: the next run sends whatever is due.
"""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import Agreement, ClientProject, Invoice, Milestone

# Days relative to the due date (negative is before it).
INVOICE_SCHEDULE = [-3, 1, 7, 14]
# Days after the agreement was sent.
AGREEMENT_SCHEDULE = [3, 7, 14]
# Days before a proposal's "valid until" date.
PROPOSAL_WARNING_DAYS = 3
# Days before auto-approval that the client gets a heads-up.
MILESTONE_WARNING_DAYS = 2


def _due(schedule, sent, start, today):
    """Whether the next reminder in `schedule` (counted from `start`) is due."""
    return sent < len(schedule) and today >= start + timedelta(days=schedule[sent])


def _bump(obj, value=None):
    obj.reminders_sent = obj.reminders_sent + 1 if value is None else value
    obj.save(update_fields=["reminders_sent"])


def invoices(today, dry_run=False):
    done = []
    for inv in Invoice.objects.filter(status="sent").select_related("project__client"):
        start = inv.due_date or (timezone.localdate(inv.issued_at) + timedelta(days=7) if inv.issued_at else None)
        if not start or not _due(INVOICE_SCHEDULE, inv.reminders_sent, start, today):
            continue
        # Several steps can be due at once after a gap; send only the latest one.
        while inv.reminders_sent + 1 < len(INVOICE_SCHEDULE) and _due(INVOICE_SCHEDULE, inv.reminders_sent + 1, start, today):
            inv.reminders_sent += 1
        step = INVOICE_SCHEDULE[inv.reminders_sent]
        amount = f"{inv.currency} {inv.amount:,.2f}"
        if step < 0:
            text = f"Invoice {inv.number} ({amount}) is due on {start:%d %B %Y}. You can pay it in your portal."
            subject = f"Invoice {inv.number} is due soon"
        else:
            days = (today - start).days
            text = (f"Invoice {inv.number} ({amount}) was due on {start:%d %B %Y} and is now {days} "
                    f"day{'s' if days != 1 else ''} overdue. If you've already paid, reply to this email "
                    "with the payment reference and I'll match it up.")
            subject = f"Overdue: invoice {inv.number}"
        done.append(f"Invoice {inv.number}: {subject.lower()}")
        if dry_run:
            continue
        services.notify_client(inv.project.client, subject, text, reverse("portal:invoice", args=[inv.pk]))
        services.log(inv.project, None, f"Automatic reminder sent for {inv.number}")
        if step == INVOICE_SCHEDULE[-1]:
            services.notify_me(f"Invoice {inv.number} is {step} days overdue",
                               f"{inv.project.client} hasn't paid {inv.number} ({amount}) for “{inv.project}”. "
                               "That was the last automatic reminder; it's over to you now.",
                               reverse("admin_panel:invoices"))
        _bump(inv)
    return done


def agreements(today, dry_run=False):
    done = []
    for ag in Agreement.objects.filter(status="sent", sent_at__isnull=False).select_related("client"):
        start = timezone.localdate(ag.sent_at)
        if not _due(AGREEMENT_SCHEDULE, ag.reminders_sent, start, today):
            continue
        while ag.reminders_sent + 1 < len(AGREEMENT_SCHEDULE) and _due(AGREEMENT_SCHEDULE, ag.reminders_sent + 1, start, today):
            ag.reminders_sent += 1
        done.append(f"Agreement “{ag.title}”: signature reminder")
        if dry_run:
            continue
        services.notify_client(ag.client, f"Waiting for your signature: {ag.title}",
                               f"“{ag.title}” is still waiting for your signature. It only takes a minute in your portal.",
                               reverse("portal:agreement", args=[ag.pk]))
        if ag.project:
            services.log(ag.project, None, f"Automatic signature reminder for “{ag.title}”")
        if ag.reminders_sent + 1 == len(AGREEMENT_SCHEDULE):
            services.notify_me(f"Still unsigned: {ag.title}",
                               f"{ag.client} hasn't signed “{ag.title}” after {AGREEMENT_SCHEDULE[-1]} days. "
                               "That was the last automatic reminder.",
                               reverse("admin_panel:agreement_edit", args=[ag.pk]))
        _bump(ag)
    return done


def milestones(today, dry_run=False):
    window = settings.MILESTONE_AUTO_APPROVE_DAYS
    if not window:
        return []
    done = []
    pending = Milestone.objects.filter(status="submitted", submitted_at__isnull=False,
                                       project__status="active").select_related("project__client")
    for m in pending:
        project = m.project
        approve_on = timezone.localdate(m.submitted_at) + timedelta(days=window)
        link = reverse("portal:project", args=[project.pk]) + "#milestones"
        if today >= approve_on:
            done.append(f"Milestone “{m.title}”: approved automatically")
            if dry_run:
                continue
            with transaction.atomic():
                m.status = "approved"
                m.approved_at = timezone.now()
                m.approved_by_name = f"Approved automatically after {window} days without a reply"
                m.save(update_fields=["status", "approved_at", "approved_by_name"])
                services.log(project, None, f"Milestone “{m.title}” approved automatically after {window} days")
            services.notify_client(project.client, f"Approved: {m.title}",
                                   f"“{m.title}” was sent for your sign-off {window} days ago with no reply, so it now "
                                   "counts as approved, as the service agreement sets out. If something isn't right, "
                                   "reply to this email or leave a comment in the portal.", link)
            services.notify_me(f"Milestone auto-approved: {m.title}",
                               f"“{m.title}” on “{project.title}” for {project.client} was approved automatically.",
                               reverse("admin_panel:client_project", args=[project.pk]))
        elif m.reminders_sent == 0 and today >= approve_on - timedelta(days=MILESTONE_WARNING_DAYS):
            done.append(f"Milestone “{m.title}”: sign-off reminder")
            if dry_run:
                continue
            services.notify_client(project.client, f"Waiting for your sign-off: {m.title}",
                                   f"“{m.title}” on “{project.title}” is waiting for you to approve it or ask for "
                                   f"changes. Without a reply it will count as approved on {approve_on:%d %B %Y}.", link)
            _bump(m)
    return done


def proposals(today, dry_run=False):
    """reminders_sent: 1 once the client is warned, 2 once I'm told it lapsed."""
    done = []
    sent = ClientProject.objects.filter(status="proposal", proposal_sent_at__isnull=False,
                                        proposal_valid_until__isnull=False).select_related("client")
    for p in sent:
        if p.reminders_sent < 2 and today > p.proposal_valid_until:
            done.append(f"Proposal “{p.title}”: expired")
            if dry_run:
                continue
            services.log(p, None, "Proposal expired without being accepted")
            services.notify_me(f"Proposal expired: {p.title}",
                               f"{p.client} didn't accept “{p.title}” by {p.proposal_valid_until:%d %B %Y}. "
                               "Move the date and send it again, or cancel the project.",
                               reverse("admin_panel:client_project", args=[p.pk]))
            _bump(p, 2)
        elif p.reminders_sent == 0 and today >= p.proposal_valid_until - timedelta(days=PROPOSAL_WARNING_DAYS):
            done.append(f"Proposal “{p.title}”: expiry reminder")
            if dry_run:
                continue
            services.notify_client(p.client, f"Your proposal expires soon: {p.title}",
                                   f"The proposal for “{p.title}” is valid until {p.proposal_valid_until:%d %B %Y}. "
                                   "You can read and accept it in your portal.",
                                   reverse("portal:project", args=[p.pk]))
            _bump(p)
    return done


def run(today=None, dry_run=False):
    today = today or timezone.localdate()
    return (milestones(today, dry_run) + invoices(today, dry_run)
            + agreements(today, dry_run) + proposals(today, dry_run))
