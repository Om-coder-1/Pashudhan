import hashlib
import secrets
from datetime import timedelta
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import AccountToken, RateBucket, User


def allowed(*roles, mode=None, verified=False):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user.is_active or (roles and user.role not in roles):
                raise PermissionDenied
            if mode and (user.role != User.Role.USER or request.session.get("market_mode", "BUYER") != mode):
                raise PermissionDenied
            if verified and not email_is_eligible(user):
                raise PermissionDenied(_("Verify your email to continue."))
            return view(request, *args, **kwargs)
        return wrapped
    return decorate


def rate_limit(scope, max_attempts, seconds):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method == "POST":
                now = timezone.now()
                address = request.META.get("REMOTE_ADDR", "unknown")
                key = hashlib.sha256(f"{scope}:{address}".encode()).hexdigest()
                with transaction.atomic():
                    bucket, created = RateBucket.objects.get_or_create(
                        pk=key, defaults={"expires_at": now + timedelta(seconds=seconds)}
                    )
                    if not created and bucket.expires_at <= now:
                        bucket.count = 0
                        bucket.expires_at = now + timedelta(seconds=seconds)
                    if bucket.count >= max_attempts:
                        remaining = max(1, int((bucket.expires_at - now).total_seconds()))
                        return HttpResponse(_("Too many attempts. Try again shortly."), status=429,
                                            headers={"Retry-After": str(remaining)})
                    bucket.count += 1
                    bucket.save(update_fields=["count", "expires_at"])
            return view(request, *args, **kwargs)
        return wrapped
    return decorate


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_token(purpose, email, *, user=None, issuer=None, hours=1):
    raw = secrets.token_urlsafe(32)
    AccountToken.objects.create(
        purpose=purpose, digest=digest(raw), email=email, user=user, issuer=issuer,
        expires_at=timezone.now() + timedelta(hours=hours),
    )
    return raw


def email_is_eligible(user):
    from django.conf import settings
    return not settings.REQUIRE_EMAIL_VERIFICATION or user.email_verified


def local_verification_enabled(request):
    from django.conf import settings
    return (
        settings.DEBUG and settings.REQUIRE_EMAIL_VERIFICATION and settings.LOCAL_EMAIL_VERIFICATION
        and settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend"
        and request.get_host().split(":")[0] in {"localhost", "127.0.0.1"}
        and request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}
        and not any(request.META.get(key) for key in ("HTTP_FORWARDED","HTTP_X_FORWARDED_FOR","HTTP_X_FORWARDED_HOST"))
    )
