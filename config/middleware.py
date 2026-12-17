from django.conf import settings
from django.utils.cache import add_never_cache_headers


class SecurityHeaders:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        authenticated = getattr(request, "user", None) is not None and request.user.is_authenticated
        live_request = request.method == "GET" and request.headers.get("X-Pashudhan-Live") == "1"
        if authenticated or live_request:
            add_never_cache_headers(response)
        response.setdefault(
            "Content-Security-Policy",
            f"default-src 'self'; img-src 'self' blob: data: {settings.MAP_TILE_ORIGIN}; object-src 'none'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'none'",
        )
        response.setdefault("Permissions-Policy", "geolocation=(self), camera=(), microphone=()")
        return response
