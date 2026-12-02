import io
import os
import shutil
import sqlite3
import tarfile
import tempfile
import time
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import ContactMessage, Post, Project


class PageTests(TestCase):
    def test_home_shows_education_projects_and_email(self):
        resp = self.client.get(reverse("home"))
        self.assertContains(resp, "MSc. Industrial Engineering")
        self.assertContains(resp, "ALX Data Engineering")
        self.assertContains(resp, "KujaConnect")  # seeded by migration 0002
        self.assertContains(resp, "mailto:lestone@mandieka.co.ke")

    def test_projects_page_groups_by_category(self):
        resp = self.client.get(reverse("project_list"))
        self.assertContains(resp, "Nywele Nyumbani")
        self.assertContains(resp, "<h2", count=2)  # Software and Data
        Project.objects.filter(title="KujaConnect").update(is_published=False)
        self.assertNotContains(self.client.get(reverse("project_list")), "KujaConnect")

    @override_settings(DEBUG=False)
    def test_unknown_page_uses_friendly_404(self):
        resp = self.client.get("/no-such-page/")
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "This page doesn't exist", status_code=404)


class BlogTests(TestCase):
    def setUp(self):
        self.live = Post.objects.create(title="Hello Data", topic="Data", body="## Intro\n\nSome **bold** text.", is_published=True)
        self.draft = Post.objects.create(title="Secret Draft", body="wip")
        self.future = Post.objects.create(title="Tomorrow", body="soon", is_published=True,
                                          published_at=timezone.now() + timedelta(days=1))

    def test_slug_is_made_from_title_and_kept_unique(self):
        self.assertEqual(self.live.slug, "hello-data")
        self.assertEqual(Post.objects.create(title="Hello Data", body="x").slug, "hello-data-2")

    def test_summary_is_plain_text(self):
        self.assertEqual(self.live.summary, "Intro Some bold text.")

    def test_list_shows_only_published_posts(self):
        resp = self.client.get(reverse("post_list"))
        self.assertContains(resp, "Hello Data")
        self.assertNotContains(resp, "Secret Draft")
        self.assertNotContains(resp, "Tomorrow")

    def test_topic_filter(self):
        Post.objects.create(title="Lean Thinking", topic="Industrial Engineering", body="x", is_published=True)
        resp = self.client.get(reverse("post_list"), {"topic": "data"})
        self.assertContains(resp, "Hello Data")
        self.assertNotContains(resp, "Lean Thinking")

    def test_detail_renders_markdown_and_escapes_html(self):
        self.live.body = "## Intro\n\n**bold** <script>alert(1)</script> [x](javascript:alert(1))"
        self.live.save()
        resp = self.client.get(self.live.get_absolute_url())
        self.assertContains(resp, "<h2>Intro</h2>", html=False)
        self.assertContains(resp, "<strong>bold</strong>")
        self.assertNotContains(resp, "<script>alert(1)")
        self.assertNotContains(resp, 'href="javascript:')

    def test_drafts_are_hidden_except_from_staff(self):
        self.assertEqual(self.client.get(self.draft.get_absolute_url()).status_code, 404)
        staff = get_user_model().objects.create_user("me", password="x", is_staff=True)
        self.client.force_login(staff)
        self.assertContains(self.client.get(self.draft.get_absolute_url()), "Draft — only you")

    def test_home_shows_latest_posts_and_feed_works(self):
        self.assertContains(self.client.get(reverse("home")), "Hello Data")
        feed = self.client.get(reverse("post_feed"))
        self.assertContains(feed, "Hello Data")
        self.assertNotContains(feed, "Secret Draft")


class ContactTests(TestCase):
    data = {"name": "Amina", "email": "amina@example.com", "subject": "Role", "message": "Hello Lestone"}

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_message_is_saved_and_emailed(self):
        resp = self.client.post(reverse("contact"), self.data, follow=True)
        self.assertContains(resp, "Your message has been sent")
        msg = ContactMessage.objects.get()
        self.assertTrue(msg.email_sent)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["lestone@mandieka.co.ke"])
        self.assertEqual(mail.outbox[0].reply_to, ["amina@example.com"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
                       EMAIL_HOST="127.0.0.1", EMAIL_PORT=1)
    def test_message_is_kept_when_email_fails(self):
        with self.assertLogs("core.views", "ERROR"):
            self.client.post(reverse("contact"), self.data)
        self.assertFalse(ContactMessage.objects.get().email_sent)

    def test_sender_address_is_valid_for_smtp(self):
        from django.conf import settings
        from django.core.mail.backends.smtp import EmailBackend
        EmailBackend().prep_address(settings.DEFAULT_FROM_EMAIL)  # raises if malformed

    def test_invalid_form_shows_errors(self):
        resp = self.client.post(reverse("contact"), {**self.data, "email": "nope"})
        self.assertEqual(resp.status_code, 400)
        self.assertContains(resp, "valid email", status_code=400)
        self.assertFalse(ContactMessage.objects.exists())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_honeypot_drops_bots_silently(self):
        resp = self.client.post(reverse("contact"), {**self.data, "website": "http://spam"}, follow=True)
        self.assertContains(resp, "Your message has been sent")
        self.assertFalse(ContactMessage.objects.exists())
        self.assertEqual(mail.outbox, [])


class BackupTests(TransactionTestCase):
    # Not TestCase: SQLite can't back up a connection while the test's transaction is open.
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "private").mkdir()
        (self.tmp / "private" / "contract.pdf").write_bytes(b"%PDF")
        self.backups = self.tmp / "backups"
        self.settings_cm = override_settings(BACKUP_DIR=self.backups, MEDIA_ROOT=self.tmp / "media",
                                             PRIVATE_MEDIA_ROOT=self.tmp / "private")
        self.settings_cm.enable()
        self.addCleanup(self.settings_cm.disable)

    def run_backup(self, *args):
        call_command("backup_site", *args, stdout=io.StringIO())
        return sorted(self.backups.glob("site-*.tar.gz"))

    def test_archive_holds_a_readable_database_and_client_files(self):
        Project.objects.create(title="Backed up", summary="x")
        [archive] = self.run_backup()
        with tarfile.open(archive) as tar:
            self.assertIn("private_media/contract.pdf", tar.getnames())
            tar.extract("db.sqlite3", self.tmp, filter="data")
        db = sqlite3.connect(self.tmp / "db.sqlite3")
        self.assertEqual(db.execute("select count(*) from core_project where title='Backed up'").fetchone(), (1,))
        db.close()
        self.assertEqual(oct(archive.stat().st_mode & 0o777), "0o600")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].attachments[0][0], archive.name)

    def test_old_copies_are_pruned(self):
        self.backups.mkdir()
        old, recent = self.backups / "site-20200101-030000.tar.gz", self.backups / "site-20200102-030000.tar.gz"
        old.write_bytes(b"x")
        recent.write_bytes(b"x")
        stale = time.time() - 15 * 86400
        os.utime(old, (stale, stale))
        archives = self.run_backup("--no-email")
        self.assertNotIn(old, archives)
        self.assertIn(recent, archives)
        self.assertEqual(mail.outbox, [])

    @override_settings(BACKUP_EMAIL_MAX_MB=0)
    def test_large_archive_is_not_attached(self):
        self.run_backup()
        self.assertEqual(mail.outbox[0].attachments, [])
        self.assertIn("isn't attached", mail.outbox[0].body)
