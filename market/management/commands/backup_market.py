import sqlite3
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection


class Command(BaseCommand):
    help = "Create a consistent SQLite database backup. Back up media separately with writes paused."

    def add_arguments(self, parser):
        parser.add_argument("destination")

    def handle(self,*args,**options):
        if connection.vendor != "sqlite":
            raise CommandError("Use pg_dump for PostgreSQL.")
        path = Path(options["destination"]).expanduser().resolve()
        try:
            path.touch(mode=0o600, exist_ok=False)
        except OSError as error:
            raise CommandError("Choose a new writable destination path.") from error
        try:
            connection.ensure_connection()
            with sqlite3.connect(path) as backup:
                connection.connection.backup(backup)
                if backup.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise CommandError("The SQLite backup failed its integrity check.")
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self.stdout.write(self.style.SUCCESS(f"Backup saved to {path}"))
