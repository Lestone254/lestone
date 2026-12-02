from django.core.management.base import BaseCommand

from clients import reminders


class Command(BaseCommand):
    help = ("Send due client reminders, approve milestones past their sign-off window and flag expired "
            "proposals. Run once a day from cron; running it more often is harmless.")

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="List what would happen without doing it.")

    def handle(self, *args, dry_run=False, **options):
        done = reminders.run(dry_run=dry_run)
        prefix = "[dry run] " if dry_run else ""
        for line in done:
            self.stdout.write(prefix + line)
        self.stdout.write(f"{prefix}{len(done)} action{'s' if len(done) != 1 else ''}.")
