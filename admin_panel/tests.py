from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import ContactMessage, Education, Post, Project, SiteProfile

User = get_user_model()

PAGES = ["dashboard", "posts", "post_create", "projects", "project_create", "messages",
         "profile", "education_create", "password_change"]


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
