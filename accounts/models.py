from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from config.india import STATE_CHOICES


class AccountManager(UserManager):
    use_in_migrations = True

    def _create_user_object(self, username, email, password, **extra_fields):
        email = (email or username).strip().casefold()
        return super()._create_user_object(email, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields["role"] = "ADMIN"
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", _("Administrator")
        REVIEWER = "REVIEWER", _("Listing Reviewer")
        USER = "USER", _("Marketplace user")

    email = models.EmailField(unique=True, verbose_name=_("Email address"))
    role = models.CharField(max_length=8, choices=Role, default=Role.USER, db_index=True)
    email_verified = models.BooleanField(default=False)
    closed_at = models.DateTimeField(null=True, blank=True)
    session_version = models.PositiveIntegerField(default=0)
    objects = AccountManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["role"], condition=Q(role="ADMIN"), name="single_market_admin"),
            models.CheckConstraint(condition=Q(role__in=["ADMIN", "REVIEWER", "USER"]), name="valid_account_role"),
            models.CheckConstraint(
                condition=~Q(role="ADMIN") | Q(is_active=True, closed_at__isnull=True),
                name="administrator_stays_active",
            ),
        ]

    def __str__(self):
        return self.get_full_name().strip() or self.email


class Profile(models.Model):
    map_point = models.JSONField(default=dict, blank=True)
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="profile")
    phone = models.CharField(max_length=16, blank=True)
    language = models.CharField(max_length=2, default="en", choices=[("en", "English"), ("mr", "मराठी"), ("hi", "हिन्दी")])
    state = models.CharField(max_length=55, choices=STATE_CHOICES, blank=True, default="")
    district = models.CharField(max_length=60, blank=True)
    locality = models.CharField(max_length=100, blank=True)
    taluka = models.CharField(max_length=80, blank=True)
    pin = models.CharField(max_length=6, blank=True)
    address = models.CharField(max_length=160, blank=True)
    consent_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class SellerVerification(models.Model):
    class State(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        VERIFIED = "VERIFIED", _("Verified")
        REJECTED = "REJECTED", _("Rejected")
        SUSPENDED = "SUSPENDED", _("Suspended")

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="seller")
    business_name = models.CharField(max_length=120, blank=True)
    evidence = models.FileField(upload_to="private/sellers/")
    state = models.CharField(max_length=12, choices=State, default=State.PENDING, db_index=True)
    notes = models.TextField(blank=True)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class AccountToken(models.Model):
    class Purpose(models.TextChoices):
        VERIFY = "VERIFY", _("Verify email")
        INVITE = "INVITE", _("Reviewer invitation")

    purpose = models.CharField(max_length=6, choices=Purpose)
    digest = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    email = models.EmailField()
    issuer = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class RateBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class Address(models.Model):
    state = models.CharField(max_length=55, choices=STATE_CHOICES, default="Maharashtra")
    map_point = models.JSONField(default=dict, blank=True)
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="addresses")
    label = models.CharField(max_length=70)
    line = models.CharField(max_length=160, blank=True)
    district = models.CharField(max_length=60)
    taluka = models.CharField(max_length=80, blank=True)
    locality = models.CharField(max_length=90)
    pin = models.CharField(max_length=6, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.label} · {self.locality}, {self.district} {self.pin}"

    @property
    def delivery_line(self):
        area = ", ".join(filter(None, (self.locality,self.taluka,self.district,self.state)))
        return ", ".join(filter(None, (self.line, f"{area} {self.pin}".strip())))


class MapLookup(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    result = models.JSONField(default=dict)
    expires_at = models.DateTimeField(db_index=True)
