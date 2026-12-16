from django.conf import settings
from django.contrib.auth import logout
from django.utils import translation

from .models import User
from .navigation import navigation
from .security import local_verification_enabled


class AccountMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            if request.session.get("account_version", 0) != request.user.session_version:
                logout(request)
            elif hasattr(request.user, "profile"):
                translation.activate(request.user.profile.language)
                request.LANGUAGE_CODE = translation.get_language()
        return self.get_response(request)


def market_context(request):
    user = request.user
    mode = request.session.get("market_mode", "BUYER")
    return {
        "workspace": navigation(request, mode),
        "email_verification_required":settings.REQUIRE_EMAIL_VERIFICATION,
        "local_verify_available": user.is_authenticated and user.role == User.Role.USER and not user.email_verified and local_verification_enabled(request),
        "map_tile_url": settings.MAP_TILE_URL,
        "active_mode": mode,
        "market_user": user.is_authenticated and user.role == User.Role.USER,
        "unread_count": user.notices.filter(read_at__isnull=True).count() if user.is_authenticated else 0,
    }
