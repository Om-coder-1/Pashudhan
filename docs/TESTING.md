# Verification

| Check | Result |
| --- | --- |
| Django system and migration checks | Passed. |
| SQLite suite | 36 tests passed. Covers registration and reviewer appointments, role-based access, sidebar routes, field and image limits, rejection and resubmission in all three categories, pending edits, stock and concurrent checkout, cow offers, messages and empty startup. |
| Chromium browser | Passed. Covered responsive sidebar navigation, localized public pages, map controls with controlled responses, account registration, buyer/seller modes, administrator overview, the reviewer queue and approval, and automatic catalog, order and conversation updates. |
| Fresh installation | Extracted the release, migrated and created the single administrator. Marketplace tables remained empty. |

Run `python manage.py test` to reproduce the SQLite suite. For the separate browser test, install Playwright and Chromium and run `python scripts/browser_smoke.py`. It uses a temporary database and generates its own test records and images.

Verification ran on Linux with Python 3.12 and Django 5.2.20. Public deployment, live SMTP and Windows execution were outside this verification.
