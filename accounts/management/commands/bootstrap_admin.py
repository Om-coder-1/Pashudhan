import getpass
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction

from accounts.models import Profile, User


class Command(BaseCommand):
    help = "Create the one Pashudhan administrator, or recover its credentials with --recover."

    def add_arguments(self, parser):
        parser.add_argument("--recover", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        account = User.objects.filter(role=User.Role.ADMIN).first()
        if account and not options["recover"]:
            self.stdout.write("Administrator already exists.")
            return
        email = (os.getenv("PASHUDHAN_ADMIN_EMAIL") or input("Administrator email: ")).strip().casefold()
        password = os.getenv("PASHUDHAN_ADMIN_PASSWORD") or getpass.getpass("Administrator password: ")
        if User.objects.filter(email=email).exclude(pk=account.pk if account else None).exists():
            raise CommandError("Email is already in use.")
        try:
            validate_email(email)
            validate_password(password, account or User(email=email, username=email))
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        if account:
            account.email = account.username = email
            account.session_version += 1
            account.set_password(password)
            account.save()
        else:
            account = User.objects.create_superuser(email, email, password, email_verified=True, first_name="Administrator")
            Profile.objects.create(user=account)
        self.stdout.write(self.style.SUCCESS("Administrator credentials configured."))
