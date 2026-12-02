"""Nightly backup of everything git doesn't hold: the database, uploaded media and
client files. Run from cron; see deploy.sh for the line."""
import sqlite3
import tarfile
import tempfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone


class Command(BaseCommand):
    help = "Back up the database, media and client files, prune old copies and email the archive."

    def add_arguments(self, parser):
        parser.add_argument("--no-email", action="store_true", help="Keep the copy on the server only.")

    def handle(self, *args, no_email=False, **options):
        if connection.vendor != "sqlite":
            raise CommandError("backup_site only knows how to copy a SQLite database.")
        out_dir = Path(settings.BACKUP_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
        archive = out_dir / f"site-{stamp}.tar.gz"

        with tempfile.TemporaryDirectory() as tmp:
            # SQLite's backup API gives a consistent copy even while the site is writing.
            db_copy = Path(tmp) / "db.sqlite3"
            connection.ensure_connection()
            dst = sqlite3.connect(db_copy)
            with dst:
                connection.connection.backup(dst)
            dst.close()
            with tarfile.open(archive, "w:gz") as tar:
                tar.add(db_copy, arcname="db.sqlite3")
                for name, path in (("media", settings.MEDIA_ROOT), ("private_media", settings.PRIVATE_MEDIA_ROOT)):
                    if Path(path).is_dir():
                        tar.add(path, arcname=name)
        archive.chmod(0o600)

        cutoff = timezone.now() - timedelta(days=settings.BACKUP_KEEP_DAYS)
        pruned = 0
        for old in out_dir.glob("site-*.tar.gz"):
            if old != archive and old.stat().st_mtime < cutoff.timestamp():
                old.unlink()
                pruned += 1

        size_mb = archive.stat().st_size / 1024 / 1024
        self.stdout.write(f"{timezone.localtime():%Y-%m-%d %H:%M} {archive.name} ({size_mb:.1f} MB), pruned {pruned}")
        if no_email:
            return

        msg = EmailMessage(
            subject=f"[Backup] mandieka.co.ke {stamp}",
            body=(f"Nightly backup of the database, media and client files ({size_mb:.1f} MB).\n"
                  f"Copies from the last {settings.BACKUP_KEEP_DAYS} days are on the server in {out_dir}.\n\n"
                  "To restore: stop the app, unpack this over ~/my_portofolio, then touch tmp/restart.txt."),
            from_email=settings.DEFAULT_FROM_EMAIL, to=[settings.CONTACT_EMAIL])
        if size_mb <= settings.BACKUP_EMAIL_MAX_MB:
            msg.attach_file(str(archive), "application/gzip")
        else:
            msg.body += (f"\n\nThe archive is over {settings.BACKUP_EMAIL_MAX_MB} MB, so it isn't attached; "
                         "download it from the server instead.")
        msg.send()
