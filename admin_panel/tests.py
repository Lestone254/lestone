import base64
import time
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import ContactMessage, Education, Post, Project, SiteProfile

from . import security
from .models import LoginAttempt, TwoFactor

User = get_user_model()

PAGES = ["dashboard", "posts", "post_create", "projects", "project_create", "messages",
         "profile", "education_create", "password_change", "security"]


class AccessTests(TestCase):
    def test_signed_out_visitors_are_sent_to_login(self):
        for name in PAGES:
            resp = self.client.get(reverse(f"admin_panel:{name}"))
            self.assertRedirects(resp, f"{reverse('admin_panel:login')}?next={reverse(f'admin_panel:{name}')}",
                                 fetch_redirect_response=False)

    def test_non_staff_are_refused(self):
        self.client.force_login(User.objects.create_user("visitor", password="x"))
        self.assertEqual(self.client.get(reverse("admin_panel:dashboard")).status_code, 403)

    def test_login_page_signs_staff_in(self):
        User.objects.create_user("me", password="s3cret-pass", is_staff=True)
        resp = self.client.post(reverse("admin_panel:login"), {"username": "me", "password": "s3cret-pass"})
        self.assertRedirects(resp, reverse("admin_panel:dashboard"))

    def test_every_page_loads_for_staff(self):
        self.client.force_login(User.objects.create_user("me", password="x", is_staff=True))
        Post.objects.create(title="Hello", body="Hi", is_published=True)
        ContactMessage.objects.create(name="A", email="a@example.com", message="Hi there")
        for name in PAGES:
            self.assertEqual(self.client.get(reverse(f"admin_panel:{name}")).status_code, 200, name)


class PanelTestCase(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("me", password="x", is_staff=True))


class PostTests(PanelTestCase):
    def test_create_post(self):
        resp = self.client.post(reverse("admin_panel:post_create"), {
            "title": "My first post", "slug": "", "topic": "Data", "excerpt": "",
            "body": "## Hi", "is_published": "on", "published_at": "2026-01-01T09:00",
        })
        self.assertRedirects(resp, reverse("admin_panel:posts"))
        post = Post.objects.get()
        self.assertEqual(post.slug, "my-first-post")
        self.assertEqual(post.status, "published")

    def test_tabs_split_drafts_scheduled_and_published(self):
        Post.objects.create(title="Draft one", body="x")
        Post.objects.create(title="Later one", body="x", is_published=True, published_at=timezone.now() + timedelta(days=2))
        Post.objects.create(title="Live one", body="x", is_published=True)
        resp = self.client.get(reverse("admin_panel:posts"), {"show": "scheduled"})
        self.assertContains(resp, "Later one")
        self.assertNotContains(resp, "Draft one")
        self.assertNotContains(resp, "Live one")

    def test_publish_unpublish_and_delete(self):
        post = Post.objects.create(title="Draft", body="x", published_at=timezone.now() + timedelta(days=5))
        url = reverse("admin_panel:post_action", args=[post.pk])
        self.client.post(url, {"action": "publish"})
        post.refresh_from_db()
        self.assertEqual(post.status, "published")  # publishing now also brings a future date forward
        self.client.post(url, {"action": "unpublish"})
        post.refresh_from_db()
        self.assertEqual(post.status, "draft")
        self.client.post(url, {"action": "delete"})
        self.assertFalse(Post.objects.exists())

    def test_next_cannot_redirect_off_site(self):
        post = Post.objects.create(title="Draft", body="x")
        resp = self.client.post(reverse("admin_panel:post_action", args=[post.pk]),
                                {"action": "publish", "next": "https://evil.example.com/"})
        self.assertRedirects(resp, reverse("admin_panel:posts"))

    def test_preview_renders_markdown_safely(self):
        resp = self.client.post(reverse("admin_panel:markdown_preview"), {"text": "**hi** <script>x</script>"})
        self.assertContains(resp, "<strong>hi</strong>")
        self.assertNotContains(resp, "<script>")


class ProjectTests(PanelTestCase):
    def test_toggle_and_reorder(self):
        first, second = Project.objects.order_by("order")[:2]  # seeded by migration
        url = reverse("admin_panel:project_action", args=[second.pk])
        self.client.post(url, {"action": "up"})
        self.assertEqual(list(Project.objects.values_list("pk", flat=True)[:2]), [second.pk, first.pk])
        self.client.post(url, {"action": "featured"})
        second.refresh_from_db()
        self.assertFalse(second.featured)

    def test_create_project(self):
        resp = self.client.post(reverse("admin_panel:project_create"), {
            "title": "Factory dashboard", "category": "engineering", "summary": "OEE tracking",
            "description": "", "tech": "Power BI", "icon": "factory", "live_url": "", "repo_url": "",
            "featured": "on", "is_published": "on", "order": 9,
        })
        self.assertRedirects(resp, reverse("admin_panel:projects"))
        self.assertContains(self.client.get(reverse("home")), "Factory dashboard")


class MessageTests(PanelTestCase):
    def setUp(self):
        super().setUp()
        self.msg = ContactMessage.objects.create(name="Amina", email="amina@example.com",
                                                 subject="Role", message="Are you free?")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_reply_emails_sender_and_marks_handled(self):
        self.client.post(reverse("admin_panel:message_action", args=[self.msg.pk]),
                         {"action": "reply", "reply": "Yes, let's talk on Monday."})
        self.msg.refresh_from_db()
        self.assertTrue(self.msg.handled)
        self.assertEqual(self.msg.reply_text, "Yes, let's talk on Monday.")
        self.assertEqual(mail.outbox[0].to, ["amina@example.com"])
        self.assertEqual(mail.outbox[0].subject, "Re: Role")
        self.assertIn("> Are you free?", mail.outbox[0].body)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="127.0.0.1", EMAIL_PORT=1)
    def test_failed_reply_is_not_recorded(self):
        with self.assertLogs("admin_panel.views", "ERROR"):
            self.client.post(reverse("admin_panel:message_action", args=[self.msg.pk]),
                             {"action": "reply", "reply": "Hello there"})
        self.msg.refresh_from_db()
        self.assertFalse(self.msg.handled)
        self.assertEqual(self.msg.reply_text, "")

    def test_open_message_and_sidebar_count(self):
        resp = self.client.get(reverse("admin_panel:messages"), {"open": self.msg.pk})
        self.assertContains(resp, "Are you free?")
        self.assertEqual(resp.context["panel_new_messages"], 1)
        self.client.post(reverse("admin_panel:message_action", args=[self.msg.pk]), {"action": "handled"})
        self.assertEqual(self.client.get(reverse("admin_panel:messages")).context["panel_new_messages"], 0)


class ProfileTests(PanelTestCase):
    def test_profile_edit_shows_on_home_page(self):
        data = {f: getattr(SiteProfile.load(), f) for f in
                ["tagline", "bio_short", "bio_long", "bio_extra", "stats", "skills",
                 "linkedin_url", "github_url", "data_portfolio_url", "cv_url"]}
        data.update(tagline="Data meets the factory floor.", stats="3 | Live platforms",
                    skills="Tools: Excel, Power BI", cv_url="https://example.com/cv.pdf")
        self.assertRedirects(self.client.post(reverse("admin_panel:profile"), data), reverse("admin_panel:profile"))
        home = self.client.get(reverse("home"))
        self.assertContains(home, "Data meets the factory floor.")
        self.assertContains(home, "Live platforms")
        self.assertContains(home, "Power BI")
        self.assertContains(home, "https://example.com/cv.pdf")

    def test_add_and_remove_education(self):
        self.client.post(reverse("admin_panel:education_create"),
                         {"title": "Six Sigma Green Belt", "status": "completed", "detail": "", "icon": "verified", "order": 5})
        self.assertContains(self.client.get(reverse("home")), "Six Sigma Green Belt")
        item = Education.objects.get(title="Six Sigma Green Belt")
        self.client.post(reverse("admin_panel:education_edit", args=[item.pk]), {"delete": "1"})
        self.assertFalse(Education.objects.filter(pk=item.pk).exists())


class LockoutTests(TestCase):
    def setUp(self):
        self.me = User.objects.create_user("me", password="right-pass", is_staff=True)

    def sign_in(self, password, username="me", **extra):
        return self.client.post(reverse("admin_panel:login"), {"username": username, "password": password}, **extra)

    def test_five_wrong_passwords_lock_the_account_for_15_minutes(self):
        for _ in range(5):
            self.assertContains(self.sign_in("wrong"), "don&#x27;t match a staff account")
        resp = self.sign_in("right-pass")
        self.assertContains(resp, "Too many failed attempts")
        self.assertNotIn("_auth_user_id", self.client.session)
        LoginAttempt.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        self.assertRedirects(self.sign_in("right-pass"), reverse("admin_panel:dashboard"))

    def test_a_good_sign_in_resets_the_count(self):
        for _ in range(4):
            self.sign_in("wrong")
        self.assertRedirects(self.sign_in("right-pass"), reverse("admin_panel:dashboard"))
        self.client.logout()
        for _ in range(4):
            self.sign_in("wrong")
        self.assertRedirects(self.sign_in("right-pass"), reverse("admin_panel:dashboard"))

    def test_one_address_is_limited_across_accounts(self):
        for i in range(20):
            self.sign_in("x", username=f"guess{i}", REMOTE_ADDR="203.0.113.9")
        self.assertContains(self.sign_in("right-pass", REMOTE_ADDR="203.0.113.9"), "Too many failed attempts")
        self.assertRedirects(self.sign_in("right-pass", REMOTE_ADDR="198.51.100.1"), reverse("admin_panel:dashboard"))

    def test_non_staff_cannot_sign_in_to_the_panel(self):
        User.objects.create_user("visitor", password="pw-visitor")
        self.assertContains(self.sign_in("pw-visitor", username="visitor"), "don&#x27;t match a staff account")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_client_portal_login_is_limited_too(self):
        from clients.models import Client
        user = User.objects.create_user("amina@example.com", email="amina@example.com", password="pw-amina")
        Client.objects.create(name="Amina", email="amina@example.com", user=user)
        url = reverse("portal:login")
        for _ in range(5):
            self.client.post(url, {"username": "amina@example.com", "password": "nope"})
        self.assertContains(self.client.post(url, {"username": "Amina@example.com", "password": "pw-amina"}),
                            "Too many failed attempts")

    def test_signed_in_client_sees_the_form_not_a_403(self):
        self.client.force_login(User.objects.create_user("visitor", password="x"))
        self.assertContains(self.client.get(reverse("admin_panel:login")), "Sign in to the admin panel")

    def test_django_admin_login_goes_through_the_panel(self):
        self.assertRedirects(self.client.get("/admin/login/?next=/admin/"),
                             reverse("admin_panel:login") + "?next=/admin/", fetch_redirect_response=False)


class TwoFactorTests(TestCase):
    def setUp(self):
        self.me = User.objects.create_user("me", password="right-pass", is_staff=True)

    def code(self, offset=0):
        device = TwoFactor.objects.get(user=self.me)
        return security.totp(device.secret, device.last_step + 1 + offset)

    def turn_on(self):
        self.client.force_login(self.me)
        self.client.get(reverse("admin_panel:security"))
        secret = self.client.session["2fa_setup"]
        resp = self.client.post(reverse("admin_panel:security"),
                                {"action": "enable", "code": security.totp(secret, int(time.time()) // 30)})
        self.client.logout()
        return resp

    def password_step(self):
        return self.client.post(reverse("admin_panel:login"), {"username": "me", "password": "right-pass"})

    def test_turning_on_shows_recovery_codes_once(self):
        resp = self.turn_on()
        self.assertEqual(len(resp.context["new_codes"]), 8)
        self.assertEqual(len(TwoFactor.objects.get(user=self.me).recovery_codes), 8)

    def test_wrong_setup_code_turns_nothing_on(self):
        self.client.force_login(self.me)
        self.client.get(reverse("admin_panel:security"))
        self.client.post(reverse("admin_panel:security"), {"action": "enable", "code": "000000"})
        self.assertFalse(TwoFactor.objects.exists())

    def test_sign_in_needs_the_code_after_the_password(self):
        self.turn_on()
        self.assertRedirects(self.password_step(), reverse("admin_panel:login_verify"))
        self.assertNotIn("_auth_user_id", self.client.session)
        resp = self.client.post(reverse("admin_panel:login_verify"), {"code": "000000"})
        self.assertContains(resp, "That code isn&#x27;t right")
        self.assertNotIn("_auth_user_id", self.client.session)
        code = self.code()
        self.assertRedirects(self.client.post(reverse("admin_panel:login_verify"), {"code": code}),
                             reverse("admin_panel:dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.me.pk)
        # The same code can't be used again.
        self.client.logout()
        self.password_step()
        self.assertContains(self.client.post(reverse("admin_panel:login_verify"), {"code": code}), "isn&#x27;t right")

    def test_recovery_code_works_once(self):
        codes = self.turn_on().context["new_codes"]
        self.password_step()
        self.assertRedirects(self.client.post(reverse("admin_panel:login_verify"), {"code": codes[0].upper()}),
                             reverse("admin_panel:dashboard"))
        self.client.logout()
        self.password_step()
        self.assertContains(self.client.post(reverse("admin_panel:login_verify"), {"code": codes[0]}), "isn&#x27;t right")

    def test_wrong_codes_count_towards_the_lockout(self):
        self.turn_on()
        self.password_step()
        for _ in range(5):
            self.client.post(reverse("admin_panel:login_verify"), {"code": "000000"})
        resp = self.client.post(reverse("admin_panel:login_verify"), {"code": self.code()}, follow=True)
        self.assertContains(resp, "Too many failed attempts")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_code_step_times_out(self):
        self.turn_on()
        self.password_step()
        session = self.client.session
        session["2fa_pending"]["at"] -= 600
        session.save()
        resp = self.client.post(reverse("admin_panel:login_verify"), {"code": self.code()}, follow=True)
        self.assertContains(resp, "timed out")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_verify_page_without_a_password_step_goes_to_login(self):
        self.assertRedirects(self.client.get(reverse("admin_panel:login_verify")), reverse("admin_panel:login"))

    def test_turning_off_needs_a_code(self):
        self.turn_on()
        self.client.force_login(self.me)
        self.client.post(reverse("admin_panel:security"), {"action": "disable", "code": "000000"})
        self.assertTrue(TwoFactor.objects.exists())
        self.client.post(reverse("admin_panel:security"), {"action": "disable", "code": self.code()})
        self.assertFalse(TwoFactor.objects.exists())

    def test_totp_matches_the_rfc_6238_test_vector(self):
        secret = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(security.totp(secret, 59 // 30), "287082")
        self.assertEqual(security.totp(secret, 1111111109 // 30), "081804")
