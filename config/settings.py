import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[1]
environment = BASE_DIR / ".env"
if environment.is_file():
    for line in environment.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

DEBUG = os.getenv("DEBUG", "1") == "1"
SECRET_KEY = os.getenv("SECRET_KEY") or ("local-only-insecure-pashudhan-development-key-2026" if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set SECRET_KEY for production.")
ALLOWED_HOSTS = [item.strip() for item in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",") if item.strip()]
CSRF_TRUSTED_ORIGINS = os.getenv("CSRF_TRUSTED_ORIGINS", "").split()
render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
if render_host:
    if render_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(render_host)
    if f"https://{render_host}" not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(f"https://{render_host}")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", f"https://{render_host}" if render_host else "").rstrip("/")
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles", "django.contrib.humanize", "accounts", "market",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware", "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.AccountMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware", "config.middleware.SecurityHeaders",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages", "accounts.middleware.market_context",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": os.getenv("DATABASE_PATH") or BASE_DIR / "db.sqlite3",
    "OPTIONS": {"timeout": 15, "transaction_mode": "IMMEDIATE"},
}}
if os.getenv("DATABASE_ENGINE") == "postgresql":
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("PGDATABASE", "pashudhan"),
        "USER": os.getenv("PGUSER", "pashudhan"),
        "PASSWORD": os.getenv("PGPASSWORD", ""),
        "HOST": os.getenv("PGHOST", "localhost"),
        "PORT": os.getenv("PGPORT", "5432"),
        "OPTIONS": {"sslmode": os.getenv("PGSSLMODE", "prefer"), "connect_timeout": 10},
        "CONN_MAX_AGE": 60,
    }
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("mr", "मराठी"), ("hi", "हिन्दी")]
LANGUAGE_COOKIE_NAME = "pashu_language"
LANGUAGE_COOKIE_AGE = 31536000
LANGUAGE_COOKIE_SECURE = not DEBUG
LANGUAGE_COOKIE_SAMESITE = "Lax"
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = os.getenv("STATIC_ROOT") or BASE_DIR / "collected-static"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
                    else "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MEDIA_ROOT = os.getenv("MEDIA_ROOT") or BASE_DIR / "media"
MEDIA_URL = "/media/"
SUPABASE_S3_ENDPOINT = os.getenv("SUPABASE_S3_ENDPOINT", "").strip()
SUPABASE_S3_REGION = os.getenv("SUPABASE_S3_REGION", "").strip()
SUPABASE_S3_ACCESS_KEY = os.getenv("SUPABASE_S3_ACCESS_KEY", "")
SUPABASE_S3_SECRET_KEY = os.getenv("SUPABASE_S3_SECRET_KEY", "")
SUPABASE_STORAGE_BUCKET = os.getenv("SUPABASE_STORAGE_BUCKET", "pashudhan-media")
if os.getenv("MEDIA_STORAGE") == "supabase":
    if not all((SUPABASE_S3_ENDPOINT.startswith("https://"), SUPABASE_S3_REGION, SUPABASE_S3_ACCESS_KEY, SUPABASE_S3_SECRET_KEY, SUPABASE_STORAGE_BUCKET)):
        raise ImproperlyConfigured("Complete the Supabase S3 settings before starting.")
    STORAGES["default"] = {"BACKEND": "config.cloud_storage.SupabaseStorage"}
if os.getenv("COLLEGE_CLOUD") == "1" and (os.getenv("MEDIA_STORAGE") != "supabase" or os.getenv("DATABASE_ENGINE") != "postgresql"):
    raise ImproperlyConfigured("College cloud mode requires PostgreSQL and Supabase storage.")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/"
PASSWORD_RESET_TIMEOUT = 3600
SESSION_COOKIE_AGE = 86400
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if os.getenv("TRUST_HTTPS_PROXY", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 14
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o640
EMAIL_HOST = os.getenv("SMTP_HOST", "")
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST else "django.core.mail.backends.console.EmailBackend"
EMAIL_PORT = int(os.getenv("SMTP_PORT", "587"))
EMAIL_HOST_USER = os.getenv("SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("SMTP_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("SMTP_TLS", "1") == "1"
EMAIL_TIMEOUT = 10
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")
if BREVO_API_KEY:
    EMAIL_BACKEND = "config.cloud_email.BrevoBackend"
if not DEBUG and not (EMAIL_HOST or BREVO_API_KEY):
    raise ImproperlyConfigured("Configure BREVO_API_KEY or SMTP_HOST before running in production.")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "webmaster@localhost")
if not DEBUG and DEFAULT_FROM_EMAIL == "webmaster@localhost":
    raise ImproperlyConfigured("Set DEFAULT_FROM_EMAIL to a verified sender.")
if os.getenv("COLLEGE_CLOUD") == "1" and not BREVO_API_KEY:
    raise ImproperlyConfigured("College cloud mode requires BREVO_API_KEY.")
EMAIL_TRANSACTION_NOTICES = os.getenv("EMAIL_TRANSACTION_NOTICES", "0") == "1"

MAP_GEOCODER_URL = os.getenv("MAP_GEOCODER_URL", "https://nominatim.openstreetmap.org/reverse").strip()
MAP_GEOCODER_USER_AGENT = os.getenv("MAP_GEOCODER_USER_AGENT", "PashudhanMarketplace/1.2").strip()
MAP_GEOCODER_EXACT = os.getenv("MAP_GEOCODER_EXACT", "0") == "1"
LOCAL_EMAIL_VERIFICATION = os.getenv("LOCAL_EMAIL_VERIFICATION", "1") == "1"

MAP_TILE_URL = os.getenv("MAP_TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
_map_tiles = urlsplit(MAP_TILE_URL)
if _map_tiles.scheme != "https" or not _map_tiles.hostname or _map_tiles.username or _map_tiles.password:
    raise ImproperlyConfigured("MAP_TILE_URL must use an HTTPS origin without credentials.")
MAP_TILE_ORIGIN = f"https://{_map_tiles.netloc}"

REQUIRE_EMAIL_VERIFICATION = os.getenv("REQUIRE_EMAIL_VERIFICATION", "0") == "1"
MAP_SEARCH_URL = os.getenv("MAP_SEARCH_URL", "https://nominatim.openstreetmap.org/search").strip()
