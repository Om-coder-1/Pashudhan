# Workspace and transaction polish — installation notes

Source: Pashudhan-Commerce-Workflow-Complete.zip. The existing approved homepage, business-state transitions, role permissions, media and database are retained. This release changes no database schema. Preserve newer local database and media records when upgrading.

## Changes
- A final shared stylesheet, `static/css/polish.css`, constrains grid/flex items and uses content-width breakpoints for dashboard cards, listing wizard and transaction panels. No root-level overflow hiding is used.
- Public and workspace headers stay sticky; a ResizeObserver measures the header height so the independently scrollable workspace rail stays beneath it. The mobile menu collapses and stays reachable. The public navbar is not rendered in workspaces.
- Four-step wizard controls, radio choices, photo slots, live preview, action rows and narrow-width layouts are constrained and wrap without collisions in the tested cases.
- Cattle transactions show role, appointment date, explicit waiting/confirmation status, correct progress stages and next-action messages. Inspection completion is still enabled only at or after the agreed appointment time. No transaction eligibility or payment rules were weakened.
- Order receipt and fulfilment pages use the shared transaction layout. Product orders and cattle requests each have database-backed All/Active/Completed/Closed filters, cross-navigation, and actionable empty states for buyer, seller and admin history.
- Navigation highlights the parent section on transaction and seller listing detail pages. Upcoming inspections update with the dashboard's existing live refresh.

## Verification
- Existing server-side suite: 69 passing tests; separate added `market.test_polish` suite: 2 passing tests (71 total across the two runs). Member dashboard destinations, role-separated views, and inspection waiting/confirmation are covered by the new tests.
- Offline Chromium checks used actual Django-rendered templates with local CSS, scripts and fixture images embedded. The initial run checked home, buyer, seller, seller orders, buyer requests, both transaction sides, catalog, reviewer, cow and dairy at 320/390/768/900/1024/1280/1440/1920 px. No overflow or nonzero sticky-header top was reported in those logged runs; the initial visual sweep timed out while checking equipment. The final targeted run checked home, buyer, seller, buyer transaction and all four equipment steps at 390/900/1440 px, with zero detected overflow, sticky-header failures or JS page errors. These are offline layout checks, not a live end-to-end session; external services and live polling are not exercised.
- The separately scoped live-server browser test requires an installed browser and local network access. It did not pass in this environment because the expected Playwright browser executable was missing. It is now tagged `browser`, so local users can run it separately.
- No new migrations required. The packaged original database hash was checked against the source ZIP and SQLite integrity/foreign key checks returned clean results.

## Upgrade on Windows
1. Stop the existing server. Back up `db.sqlite3`, `media/` and your private `.env` (if present).
2. Extract into a new directory and copy those local files into the directory containing `manage.py`. Do not replace newer data with the included older database.
3. Install requirements and run `manage.py migrate`, `manage.py check`, `manage.py runserver`. Hard-refresh the browser (Ctrl+F5).
4. Run server tests with `python manage.py test --exclude-tag=browser`. Run the live browser test separately with `python manage.py test --tag=browser` after installing `requirements-dev.txt` and Playwright Chromium. See the existing deployment guide for production configuration.

Live GPS/geocoding, actual payment, SMTP, hosting and external transport services still require local verification. This release is not a guarantee that every untested state or browser is defect-free.
