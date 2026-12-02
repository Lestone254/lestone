import hashlib
import hmac
import io
import json
import re
import shutil
import tempfile
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import (Agreement, AgreementTemplate, ChangeRequest, Client, ClientProject, Invoice, Lead, Milestone,
                     Payment, ProjectFile, Review)

User = get_user_model()
TMP_MEDIA = tempfile.mkdtemp()


def sign(name="Amina Otieno"):
    return {"full_name": name, "agree": "on"}


@override_settings(PRIVATE_MEDIA_ROOT=TMP_MEDIA, PAYSTACK_SECRET_KEY="", PAYSTACK_PUBLIC_KEY="")
class PortalTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.staff = User.objects.create_user("me", password="x", is_staff=True)
        self.client_rec = Client.objects.create(name="Amina Otieno", email="amina@example.com", company="Acme Ltd")
        services.send_invite(self.client_rec)
        self.client_rec.refresh_from_db()
        self.user = self.client_rec.user
        self.project = ClientProject.objects.create(client=self.client_rec, title="Sales dashboard",
                                                    due_date=date(2027, 3, 1))
        self.m1 = Milestone.objects.create(project=self.project, title="Data model", amount=Decimal("40000"), order=1)
        self.m2 = Milestone.objects.create(project=self.project, title="Dashboard", amount=Decimal("60000"), order=2)
        mail.outbox.clear()

    def as_client(self):
        self.client.force_login(self.user)

    def as_staff(self):
        self.client.force_login(self.staff)


class IntakeTests(PortalTestCase):
    def test_enquiry_is_saved_and_both_sides_emailed(self):
        resp = self.client.post(reverse("start_project"), {
            "name": "Brian", "email": "brian@example.com", "service": "data", "budget": "50_150",
            "timeline": "1m", "brief": "We need a sales dashboard.", "website": "",
        })
        self.assertRedirects(resp, reverse("start_project_thanks"))
        self.assertEqual(Lead.objects.get().name, "Brian")
        self.assertEqual(len(mail.outbox), 2)

    def test_bots_filling_the_honeypot_are_ignored(self):
        self.client.post(reverse("start_project"), {
            "name": "Bot", "email": "bot@example.com", "service": "data", "budget": "lt50",
            "timeline": "1m", "brief": "spam", "website": "http://spam",
        })
        self.assertFalse(Lead.objects.exists())

    def test_staff_turns_a_lead_into_a_client(self):
        lead = Lead.objects.create(name="Brian", email="Brian@Example.com", service="data", budget="lt50",
                                   timeline="1m", brief="Dashboard")
        self.as_staff()
        self.client.post(reverse("admin_panel:lead_action", args=[lead.pk]), {"action": "convert"})
        lead.refresh_from_db()
        self.assertEqual(lead.status, "converted")
        self.assertEqual(lead.client.email, "brian@example.com")


class InviteAndLoginTests(PortalTestCase):
    def test_invite_link_sets_password_then_client_signs_in(self):
        client = Client.objects.create(name="Joy Wanjiru", email="joy@example.com")
        services.send_invite(client)
        link = re.search(r"https?://\S+/client/welcome/\S+", mail.outbox[-1].body).group(0)
        path = link.split("mandieka.co.ke", 1)[-1]
        resp = self.client.get(path, follow=True)  # Django swaps the token for a session marker
        self.assertContains(resp, "Choose a password")
        resp = self.client.post(resp.redirect_chain[-1][0], {"new_password1": "Tea-garden-2026", "new_password2": "Tea-garden-2026"})
        self.assertRedirects(resp, reverse("portal:login"))
        resp = self.client.post(reverse("portal:login"), {"username": "JOY@example.com", "password": "Tea-garden-2026"})
        self.assertRedirects(resp, reverse("portal:dashboard"))

    def test_staff_cannot_sign_in_to_the_portal(self):
        resp = self.client.post(reverse("portal:login"), {"username": "me@example.com", "password": "x"})
        self.assertEqual(resp.status_code, 200)
        self.staff.email, self.staff.username = "me@example.com", "me@example.com"
        self.staff.save()
        resp = self.client.post(reverse("portal:login"), {"username": "me@example.com", "password": "x"})
        self.assertContains(resp, "isn&#x27;t a client account")

    def test_portal_pages_need_sign_in(self):
        resp = self.client.get(reverse("portal:dashboard"))
        self.assertRedirects(resp, f"{reverse('portal:login')}?next={reverse('portal:dashboard')}")


class IsolationTests(PortalTestCase):
    def test_draft_proposals_are_hidden_and_other_clients_projects_404(self):
        self.as_client()
        self.assertEqual(self.client.get(reverse("portal:project", args=[self.project.pk])).status_code, 404)
        other = Client.objects.create(name="Other", email="other@example.com")
        theirs = ClientProject.objects.create(client=other, title="Theirs", status="active")
        self.assertEqual(self.client.get(reverse("portal:project", args=[theirs.pk])).status_code, 404)
        inv = Invoice.objects.create(project=theirs, title="X", amount=10, status="sent")
        self.assertEqual(self.client.get(reverse("portal:invoice", args=[inv.pk])).status_code, 404)


class ProposalAndMilestoneTests(PortalTestCase):
    def test_send_and_accept_proposal(self):
        self.as_staff()
        self.client.post(reverse("admin_panel:client_project_action", args=[self.project.pk]), {"action": "send_proposal"})
        self.assertIn("Proposal", mail.outbox[-1].subject)
        self.as_client()
        resp = self.client.get(reverse("portal:project", args=[self.project.pk]))
        self.assertContains(resp, "Accept this proposal")
        self.assertContains(resp, "KES 100,000.00")
        self.client.post(reverse("portal:accept_proposal", args=[self.project.pk]), {"full_name": "Amina"})
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "proposal")  # one name is not a full name
        self.client.post(reverse("portal:accept_proposal", args=[self.project.pk]), sign())
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "active")
        self.assertEqual(self.project.accepted_name, "Amina Otieno")
        self.assertEqual(self.project.accepted_ip, "127.0.0.1")

    def test_sign_off_and_revision(self):
        self.project.status = "active"
        self.project.save()
        self.as_staff()
        self.client.post(reverse("admin_panel:milestone_action", args=[self.m1.pk]), {"action": "submit"})
        self.as_client()
        self.client.post(reverse("portal:milestone_action", args=[self.m1.pk]), {"action": "revision", "note": "Add a region filter"})
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.status, "revision")
        self.assertTrue(self.project.comments.filter(body__contains="region filter").exists())
        self.as_staff()
        self.client.post(reverse("admin_panel:milestone_action", args=[self.m1.pk]), {"action": "submit"})
        self.as_client()
        self.client.post(reverse("portal:milestone_action", args=[self.m1.pk]), {"action": "approve"})
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.status, "approved")
        self.assertEqual(self.project.progress, 50)


class InvoiceTests(PortalTestCase):
    def setUp(self):
        super().setUp()
        self.project.status = "active"
        self.project.save()

    def make_invoice(self):
        self.as_staff()
        resp = self.client.post(reverse("admin_panel:milestone_action", args=[self.m1.pk]), {"action": "invoice"})
        inv = Invoice.objects.get()
        self.assertRedirects(resp, reverse("admin_panel:invoice_edit", args=[inv.pk]))
        self.client.post(reverse("admin_panel:invoice_action", args=[inv.pk]), {"action": "send"})
        inv.refresh_from_db()
        return inv

    def test_invoice_number_send_and_manual_payment(self):
        inv = self.make_invoice()
        self.assertRegex(inv.number, r"^INV-\d{4}-\d{4}$")
        self.assertEqual(inv.status, "sent")
        self.as_client()
        resp = self.client.get(reverse("portal:invoice", args=[inv.pk]))
        self.assertContains(resp, "KES 40,000.00")
        self.assertNotContains(resp, "Pay now")  # Paystack keys aren't set
        self.as_staff()
        self.client.post(reverse("admin_panel:invoice_action", args=[inv.pk]),
                         {"action": "paid", "method": "mpesa", "reference": "sgh12abc"})
        inv.refresh_from_db()
        self.assertEqual(inv.status, "paid")
        self.assertEqual(Payment.objects.get().reference, "SGH12ABC")
        self.assertTrue(any("Receipt" in m.subject for m in mail.outbox))
        self.assertEqual(self.project.paid, Decimal("40000"))

    @override_settings(PAYSTACK_SECRET_KEY="sk_test_x", PAYSTACK_PUBLIC_KEY="pk_test_x")
    def test_paystack_checkout_return_and_webhook(self):
        inv = self.make_invoice()
        self.as_client()
        with mock.patch("clients.paystack.initialize", return_value="https://checkout.paystack.com/abc") as init:
            resp = self.client.post(reverse("portal:pay", args=[inv.pk]))
        self.assertRedirects(resp, "https://checkout.paystack.com/abc", fetch_redirect_response=False)
        self.assertEqual(init.call_args.kwargs["amount"], Decimal("40000.00"))
        payment = Payment.objects.get()

        # Wrong amount coming back from Paystack must not mark the invoice paid.
        with mock.patch("clients.paystack.verify", return_value={"status": "success", "amount": 100, "currency": "KES"}):
            self.client.get(reverse("portal:paystack_return") + f"?reference={payment.reference}")
        inv.refresh_from_db()
        self.assertEqual(inv.status, "sent")

        payment.status = "pending"
        payment.save()
        ok = {"status": "success", "amount": 4000000, "currency": "KES", "channel": "mobile_money"}
        body = json.dumps({"event": "charge.success", "data": {"reference": payment.reference}}).encode()
        resp = self.client.post(reverse("portal:paystack_webhook"), body, content_type="application/json",
                                HTTP_X_PAYSTACK_SIGNATURE="wrong")
        self.assertEqual(resp.status_code, 400)
        sig = hmac.new(b"sk_test_x", body, hashlib.sha512).hexdigest()
        with mock.patch("clients.paystack.verify", return_value=ok):
            resp = self.client.post(reverse("portal:paystack_webhook"), body, content_type="application/json",
                                    HTTP_X_PAYSTACK_SIGNATURE=sig)
            self.assertEqual(resp.status_code, 200)
            # The redirect back arriving after the webhook changes nothing.
            self.client.get(reverse("portal:paystack_return") + f"?reference={payment.reference}")
        inv.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual((inv.status, payment.status, payment.channel), ("paid", "success", "mobile_money"))
        self.assertEqual(sum("Receipt" in m.subject for m in mail.outbox), 1)


class AgreementTests(PortalTestCase):
    def test_template_send_sign_and_lock(self):
        self.as_staff()
        tpl = AgreementTemplate.objects.get(kind="nda")  # seeded by migration
        resp = self.client.post(reverse("admin_panel:agreement_create", args=[self.client_rec.pk]),
                                {"template": tpl.pk, "kind": "nda", "title": "", "project": "", "body": "", "use_template": "1"})
        ag = Agreement.objects.get()
        self.assertRedirects(resp, reverse("admin_panel:agreement_edit", args=[ag.pk]))
        self.assertIn("Acme Ltd", ag.body)
        self.assertNotIn("{client_company}", ag.body)
        self.client.post(reverse("admin_panel:agreement_edit", args=[ag.pk]),
                         {"kind": "nda", "title": ag.title, "project": "", "body": ag.body, "send": "1"})
        ag.refresh_from_db()
        self.assertEqual(ag.status, "sent")

        self.as_client()
        self.client.post(reverse("portal:agreement", args=[ag.pk]), sign())
        ag.refresh_from_db()
        self.assertEqual(ag.status, "signed")
        self.assertTrue(ag.is_intact)
        self.assertEqual(ag.body_hash, hashlib.sha256(ag.body.encode()).hexdigest())
        self.assertTrue(any("Signed:" in m.subject for m in mail.outbox))

        # Signed agreements can't be edited through the panel.
        self.as_staff()
        self.client.post(reverse("admin_panel:agreement_edit", args=[ag.pk]),
                         {"kind": "nda", "title": "Changed", "project": "", "body": "Changed"})
        ag.refresh_from_db()
        self.assertTrue(ag.is_intact)
        self.assertNotEqual(ag.title, "Changed")


class ChangeRequestTests(PortalTestCase):
    def test_request_quote_approve_creates_signed_extension(self):
        self.project.status = "active"
        self.project.save()
        self.as_client()
        self.client.post(reverse("portal:change_request_new", args=[self.project.pk]),
                         {"title": "Add a mobile view", "description": "Managers want it on phones."})
        cr = ChangeRequest.objects.get()
        self.as_staff()
        self.client.post(reverse("admin_panel:change_request_action", args=[cr.pk]),
                         {"action": "quote", "amount": "25000", "extra_days": "10", "note": ""})
        self.as_client()
        resp = self.client.post(reverse("portal:change_request_decide", args=[cr.pk]), {"action": "approve", **sign()})
        cr.refresh_from_db()
        self.assertEqual(cr.status, "approved")
        self.assertRedirects(resp, reverse("portal:agreement", args=[cr.agreement.pk]))
        self.assertEqual(cr.agreement.status, "signed")
        self.assertIn("KES 25,000.00", cr.agreement.body)
        self.project.refresh_from_db()
        self.assertEqual(self.project.due_date, date(2027, 3, 1) + timedelta(days=10))
        self.assertEqual(self.project.milestones.last().amount, Decimal("25000"))


class FileTests(PortalTestCase):
    def setUp(self):
        super().setUp()
        self.project.status = "active"
        self.project.save()

    def test_upload_download_and_access(self):
        self.as_client()
        self.client.post(reverse("portal:upload", args=[self.project.pk]),
                         {"file": SimpleUploadedFile("brief.pdf", b"%PDF-1 hello"), "note": "Brief"})
        f = ProjectFile.objects.get()
        self.assertTrue(f.file.path.startswith(TMP_MEDIA))  # never the real client-files folder
        resp = self.client.get(reverse("portal:download", args=[f.pk]))
        self.assertEqual(b"".join(resp.streaming_content), b"%PDF-1 hello")
        other = User.objects.create_user("x@example.com", password="x")
        Client.objects.create(name="X", email="x@example.com", user=other)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("portal:download", args=[f.pk])).status_code, 404)

    def test_dangerous_file_types_are_refused(self):
        self.as_client()
        self.client.post(reverse("portal:upload", args=[self.project.pk]),
                         {"file": SimpleUploadedFile("run.exe", b"MZ")})
        self.assertFalse(ProjectFile.objects.exists())


class ReviewTests(PortalTestCase):
    def test_review_after_completion_shows_on_home_once_approved(self):
        self.project.status = "active"
        self.project.save()
        self.as_client()
        self.assertRedirects(self.client.get(reverse("portal:review", args=[self.project.pk])),
                             reverse("portal:project", args=[self.project.pk]))
        self.as_staff()
        self.client.post(reverse("admin_panel:client_project_action", args=[self.project.pk]),
                         {"action": "status", "status": "completed"})
        self.assertIn("review", mail.outbox[-1].body)
        self.as_client()
        self.client.post(reverse("portal:review", args=[self.project.pk]), {
            "rating": "5", "title": "Superb", "body": "Clear, fast and reliable.",
            "display_name": "Amina O.", "role": "CEO, Acme Ltd", "allow_publish": "on"})
        r = Review.objects.get()
        self.assertNotContains(self.client.get(reverse("home")), "Clear, fast and reliable.")
        self.as_staff()
        self.client.post(reverse("admin_panel:review_action", args=[r.pk]), {"action": "approve"})
        self.assertContains(self.client.get(reverse("home")), "Clear, fast and reliable.")


class AdminPagesTests(PortalTestCase):
    def test_every_client_page_loads(self):
        self.project.status = "active"
        self.project.save()
        inv = Invoice.objects.create(project=self.project, title="Deposit", amount=10)
        ag = Agreement.objects.create(client=self.client_rec, title="NDA", body="x")
        ChangeRequest.objects.create(project=self.project, title="More", description="More please")
        Lead.objects.create(name="L", email="l@example.com", service="data", budget="lt50", timeline="1m", brief="b")
        Review.objects.create(client=self.client_rec, rating=4, body="Good", display_name="A")
        self.as_staff()
        for url in [
            reverse("admin_panel:dashboard"), reverse("admin_panel:leads"), reverse("admin_panel:clients"),
            reverse("admin_panel:client_create"), reverse("admin_panel:client_detail", args=[self.client_rec.pk]),
            reverse("admin_panel:client_edit", args=[self.client_rec.pk]),
            reverse("admin_panel:client_project_create", args=[self.client_rec.pk]),
            reverse("admin_panel:client_project", args=[self.project.pk]),
            reverse("admin_panel:client_project_edit", args=[self.project.pk]),
            reverse("admin_panel:invoices"), reverse("admin_panel:invoice_edit", args=[inv.pk]),
            reverse("admin_panel:invoice_view", args=[inv.pk]), reverse("admin_panel:agreements"),
            reverse("admin_panel:agreement_edit", args=[ag.pk]),
            reverse("admin_panel:agreement_create", args=[self.client_rec.pk]),
            reverse("admin_panel:agreement_template_create"), reverse("admin_panel:reviews"),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_project_with_milestones_is_created_in_one_form(self):
        self.as_staff()
        resp = self.client.post(reverse("admin_panel:client_project_create", args=[self.client_rec.pk]), {
            "title": "Website", "summary": "", "status": "proposal", "proposal": "Scope", "currency": "KES",
            "proposal_valid_until": "", "start_date": "", "due_date": "",
            "m-TOTAL_FORMS": "2", "m-INITIAL_FORMS": "0", "m-MIN_NUM_FORMS": "0", "m-MAX_NUM_FORMS": "1000",
            "m-0-title": "Design", "m-0-amount": "20000", "m-0-order": "1", "m-0-description": "", "m-0-due_date": "",
            "m-1-title": "Build", "m-1-amount": "50000", "m-1-order": "2", "m-1-description": "", "m-1-due_date": "",
        })
        project = ClientProject.objects.get(title="Website")
        self.assertRedirects(resp, reverse("admin_panel:client_project", args=[project.pk]))
        self.assertEqual(project.total, Decimal("70000"))

    def test_every_portal_page_loads(self):
        self.project.status = "active"
        self.project.save()
        inv = Invoice.objects.create(project=self.project, title="Deposit", amount=10, status="sent")
        ag = Agreement.objects.create(client=self.client_rec, title="NDA", body="x", status="sent")
        self.as_client()
        for url in [reverse("portal:dashboard"), reverse("portal:project", args=[self.project.pk]),
                    reverse("portal:invoices"), reverse("portal:invoice", args=[inv.pk]),
                    reverse("portal:agreements"), reverse("portal:agreement", args=[ag.pk]),
                    reverse("portal:password")]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        for url in [reverse("portal:login"), reverse("portal:reset"), reverse("start_project")]:
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 200, url)


class ReminderTests(PortalTestCase):
    """The daily `client_reminders` run."""

    def setUp(self):
        super().setUp()
        self.project.status = "active"
        self.project.save()
        self.today = date(2027, 1, 20)

    def run_on(self, day, **kwargs):
        from . import reminders
        return reminders.run(today=day, **kwargs)

    def submitted(self, days_ago):
        services.submit_milestone(self.m1, self.staff)
        Milestone.objects.filter(pk=self.m1.pk).update(
            submitted_at=timezone.make_aware(datetime.combine(self.today - timedelta(days=days_ago), time(10))))
        mail.outbox.clear()

    def test_milestone_warned_then_approved_once(self):
        self.submitted(5)
        self.assertEqual(self.run_on(self.today), ["Milestone “Data model”: sign-off reminder"])
        self.assertIn("count as approved on 22 January 2027", mail.outbox[0].body)
        self.assertEqual(self.run_on(self.today), [])  # no repeat the same day

        self.assertEqual(self.run_on(self.today + timedelta(days=2)), ["Milestone “Data model”: approved automatically"])
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.status, "approved")
        self.assertEqual(sorted(m.to[0] for m in mail.outbox[1:]), ["amina@example.com", settings.CONTACT_EMAIL])
        self.assertEqual(self.run_on(self.today + timedelta(days=3)), [])

    @override_settings(MILESTONE_AUTO_APPROVE_DAYS=0)
    def test_auto_approval_can_be_turned_off(self):
        self.submitted(30)
        self.assertEqual(self.run_on(self.today), [])

    def test_milestone_on_held_project_is_left_alone(self):
        self.submitted(30)
        self.project.status = "on_hold"
        self.project.save()
        self.assertEqual(self.run_on(self.today), [])

    def test_resubmitting_restarts_the_sign_off_clock(self):
        self.submitted(6)
        self.run_on(self.today)
        services.submit_milestone(self.m1, self.staff)
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.reminders_sent, 0)

    def test_invoice_reminders_follow_the_schedule_without_repeats(self):
        inv = Invoice.objects.create(project=self.project, title="Deposit", amount=10, status="sent",
                                     due_date=self.today)
        self.assertEqual(self.run_on(self.today - timedelta(days=4)), [])
        self.assertEqual(len(self.run_on(self.today - timedelta(days=3))), 1)
        self.assertIn("due soon", mail.outbox[-1].subject)
        self.assertEqual(self.run_on(self.today - timedelta(days=2)), [])
        self.run_on(self.today + timedelta(days=1))
        self.assertIn("Overdue", mail.outbox[-1].subject)
        self.assertIn("1 day overdue", mail.outbox[-1].body)
        # A long gap sends one reminder, not every missed one, and the last one tells me too.
        mail.outbox.clear()
        self.run_on(self.today + timedelta(days=20))
        self.assertEqual(len(mail.outbox), 2)
        inv.refresh_from_db()
        self.assertEqual(inv.reminders_sent, 4)
        self.assertEqual(self.run_on(self.today + timedelta(days=40)), [])

    def test_paid_and_draft_invoices_are_not_chased(self):
        Invoice.objects.create(project=self.project, title="A", amount=10, status="paid", due_date=self.today)
        Invoice.objects.create(project=self.project, title="B", amount=10, status="draft", due_date=self.today)
        self.assertEqual(self.run_on(self.today + timedelta(days=10)), [])

    def test_unsigned_agreement_reminders(self):
        sent = timezone.make_aware(datetime.combine(self.today, time(9)))
        Agreement.objects.create(client=self.client_rec, title="NDA", body="x", status="sent", sent_at=sent)
        self.assertEqual(self.run_on(self.today + timedelta(days=2)), [])
        self.assertEqual(self.run_on(self.today + timedelta(days=3)), ["Agreement “NDA”: signature reminder"])
        self.run_on(self.today + timedelta(days=7))
        mail.outbox.clear()
        self.run_on(self.today + timedelta(days=14))
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["amina@example.com", settings.CONTACT_EMAIL])
        self.assertEqual(self.run_on(self.today + timedelta(days=30)), [])

    def test_proposal_warned_then_flagged_as_expired(self):
        self.project.status = "proposal"
        self.project.proposal_valid_until = self.today
        self.project.save()
        services.send_proposal(self.project, self.staff)
        mail.outbox.clear()
        self.assertEqual(self.run_on(self.today - timedelta(days=3)), ["Proposal “Sales dashboard”: expiry reminder"])
        self.assertEqual(self.run_on(self.today), [])
        self.assertEqual(self.run_on(self.today + timedelta(days=1)), ["Proposal “Sales dashboard”: expired"])
        self.assertEqual(mail.outbox[-1].to, [settings.CONTACT_EMAIL])
        self.assertEqual(self.run_on(self.today + timedelta(days=2)), [])
        # Sending it again with a new date starts over.
        services.send_proposal(self.project, self.staff)
        self.project.refresh_from_db()
        self.assertEqual(self.project.reminders_sent, 0)

    def test_dry_run_changes_nothing(self):
        self.submitted(30)
        self.assertEqual(len(self.run_on(self.today, dry_run=True)), 1)
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.status, "submitted")
        self.assertEqual(mail.outbox, [])

    def test_command_runs(self):
        out = io.StringIO()
        call_command("client_reminders", "--dry-run", stdout=out)
        self.assertIn("[dry run] 0 actions.", out.getvalue())
