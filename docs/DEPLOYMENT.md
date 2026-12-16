# Deployment, localization, and backups

Create a fresh production database. Install `requirements-production.txt` in a Linux virtual environment. Keep the database and uploaded media in a persistent directory outside the public document root.

Set `DEBUG=0`, a unique `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `MEDIA_ROOT`, and `STATIC_ROOT`. Configure `SMTP_HOST` and the SMTP credentials, TLS options, and verified sender required by your provider. For PostgreSQL, set `DATABASE_ENGINE=postgresql` and the `PG*` values described in `.env.example`. SQLite uses `DATABASE_PATH`.

```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py bootstrap_admin
python manage.py check --deploy --fail-level WARNING
gunicorn --workers 3 --bind 127.0.0.1:8000 config.wsgi:application
```

Use an HTTPS reverse proxy. Enable `TRUST_HTTPS_PROXY` only when that proxy strips incoming forwarding headers and sets the correct `X-Forwarded-Proto`. Limit upload request size at the proxy and omit verification, invitation, and password reset tokens from access logs. Use `/health/` for application monitoring. Schedule `python manage.py maintain_market` periodically and `python manage.py clearsessions` daily.

Pause writes while taking a coordinated database and media snapshot. For SQLite, use `python manage.py backup_market /secure/backups/pashudhan.sqlite3` with a new destination. For PostgreSQL, use `pg_dump -Fc`. Protect both the database and matching media backup. Restore into a separate staging instance first, then verify accounts, orders and restricted documents before changing production traffic.

Marathi and Hindi catalogs include their compiled files. After changing translatable source text, install GNU gettext and run:

```bash
python manage.py makemessages -l mr -l hi --ignore=.venv --ignore=collected-static
python manage.py makemessages -d djangojs -l mr -l hi --ignore=.venv --ignore=collected-static
python manage.py compilemessages --ignore=.venv --ignore=collected-static
```

Before a real launch, confirm marketplace policies, privacy, animal welfare, lawful trading and food-safety requirements with the appropriate operators. The application supports offline payment acknowledgements and seller-arranged delivery or pickup.

## Map provider configuration

Leaflet is bundled under its license in `static/vendor/leaflet`. The default OpenStreetMap tile layer displays attribution and loads only when a map is opened. Place search runs only when submitted, and reverse lookups run on point selection. Both use an identifying user agent and share a provider quota. Approximate lookups and public place results are cached. Public Nominatim always receives rounded coordinates and returns area-level details. It is a best-effort service for low-volume use.

For hosted or high-traffic use, set `MAP_TILE_URL`, `MAP_SEARCH_URL`, `MAP_GEOCODER_URL` and `MAP_GEOCODER_USER_AGENT` for your own or approved providers. An approved Nominatim-compatible endpoint can set `MAP_GEOCODER_EXACT=1` for street-level lookup. Confirm the provider is authorized to process those location details. The public OpenStreetMap Nominatim endpoint remains approximate even when this flag is enabled. Set `MAP_GEOCODER_URL=` to disable lookup. Do not send private locations to a public reverse-geocoding service.

Email confirmation is off by default. To enable the one-time token flow, set `REQUIRE_EMAIL_VERIFICATION=1` and configure SMTP. Accounts without a verified address will then need to confirm before verified-account actions. If email confirmation is enabled, the local shortcut additionally requires a loopback request, console email and debug mode. Set `LOCAL_EMAIL_VERIFICATION=0` to disable that shortcut.

## Live updates

Visible marketplace pages use same-origin GET requests about every eight seconds. Keep authenticated HTML and notification responses out of shared caches. Configure production SMTP for reviewer invitations, email verification and password recovery. SQLite suits a single-server installation. For concurrent production workloads, configure the PostgreSQL settings in `.env.example` and keep media in durable storage.
