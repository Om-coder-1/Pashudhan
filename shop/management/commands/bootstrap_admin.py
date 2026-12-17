from django.core.management.base import BaseCommand,CommandError
from django.core.validators import validate_email
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from getpass import getpass
from shop.models import User,Profile
class Command(BaseCommand):
    @transaction.atomic
    def handle(self,**options):
        email=input('New administrator email: ').strip().lower()
        validate_email(email)
        if User.objects.filter(username=email).exists(): raise CommandError('Use a new email')
        pw=getpass('Choose a password: ')
        validate_password(pw)
        if getpass('Repeat password: ')!=pw: raise CommandError('Passwords differ')
        Profile.objects.create(owner=User.objects.create_user(email,email,pw,first_name='Administrator'),role='admin')
        self.stdout.write('Administrator created')
