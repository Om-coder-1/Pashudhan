# Pashudhan — Listing Studio and location release

## Baseline
This package updates the previous `Pashudhan-Professional-Redesign.zip` directly. The public homepage and its content, Django models, existing user records and media, OTP/email configuration, transaction logic and role checks are retained. The SQLite database has not been changed. No new database schema migration is needed.

## Listing studio (A + B hybrid)
- One horizontal four-step progress bar; responsive two-column form with a live preview on desktop and stacked preview on mobile.
- Fixed custom ChoiceCards rendering and radio controls inheriting full-width input CSS. Long choices use native selects, with breed text filtering. Required fields and optional details are separated; conditional fields and existing server validation remain intact.
- Cow photo guidance uses four required angles and optional extras; upload preview, camera/gallery buttons, removal, and duplicate validation remain. The final preview and listing description are generated server-side, using the existing rules.
- Background text-only draft autosave uses a CSRF-protected, owner-scoped, version-checked endpoint. It does not re-upload images or execute pending removal actions. To persist selected or removed photos, click **Save Draft** or generate the final preview. Browser-session recovery remains available for text and coordinates. The explicit save also persists a selected default farm location. Conflicting autosaves are rejected; reload to get the latest version or explicitly save to overwrite it.

## Map and addresses
- Vendored Leaflet, OpenStreetMap tiles, existing server-side Nominatim integration, geolocation, search, clickable map and draggable pin. A selected location requests reverse geocoding and fills address fields; user checks and edits incomplete rural addresses. Existing geocoding caching, provider throttling, and rounded public-provider coordinates are retained. Exact pickup coordinates are private and public maps remain approximate.
- Use a profile location or any active saved address belonging to the current account, without retyping. New drafts prefill the stored profile location. To remember a new farm address, check the default-location box and explicitly save or submit.
- Checkout and cattle request forms prefill appropriate profile location data; the buyer can edit or select a saved delivery address. Nearby catalog filter uses the buyer's saved profile map location and public approximate listing coordinates, excluding unpinned listings. Distance is approximate, not a road-route ETA.
- GPS needs browser permission and a secure context (HTTPS or localhost). OpenStreetMap tiles and reverse lookup need network access. Rural lookup may omit PIN/street; edit the fields manually. The public Nominatim endpoint receives rounded coordinates rather than a precise home/farm address; for production, configure a suitable provider as documented in `.env.example`. No API key is required for the default public service, subject to its policy and availability.

## Reviewer and buyer workspace
- Reviewer queue shows actual pending/assigned/correction/history counts, search by listing title/district/seller email, category and assignment filtering, row actions, and existing claim/review permissions. Private review photographs are displayed only to the assigned reviewer. The individual verification page retains correction reason, angle replacement, approval/rejection and evidence functionality. Approval is listing review, not a veterinary certificate.
- Buyer dashboard shows real active order/cattle counts, recent published listings, quick category links, messages, saved addresses, compare and cart. Existing buyer/seller order, offer, messaging and handover flows remain connected to their original backend. Email verification remains a prerequisite for protected buyer actions.

## Verification scope
Backend: Django system check and migration check passed. Existing transaction, inventory, review, permissions and account tests plus new studio tests exercise actual Django requests. See `TEST_RESULTS.txt` for the final test output summary.

Browser: server-rendered HTML, local CSS and real local JavaScript were loaded into Chromium with mocked external fetch responses. At 320, 360, 390, 768, 1024 and 1440px all three listing categories had no horizontal overflow, horizontal progress alignment and intrinsic-size radio controls; next/back navigation, live preview and saved-address interactions were exercised. Cow four-photo selection and map-click field filling were also exercised; no JS errors in this offline scenario. Homepage, buyer and reviewer pages were checked at 390 and 1440px. The accompanying screenshots show test accounts and sample input, not new data in the shipped database.

The environment blocks live localhost browser navigation and external map services, so full live-server browser E2E, real-world GPS, live tile/geocoder requests, physical phone camera, external SMTP and production payment/delivery integrations are not verified. Run the live browser suite locally using `requirements-dev.txt` and Playwright Chromium. No external payment gateway was added; existing direct-payment workflows remain.

## Windows startup
Extract into a new directory, keeping a backup of your current project and its database/media. From the extracted Pashudhan directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver
```

Open `http://127.0.0.1:8000/`. Copy your existing private `.env` if applicable. If the old CSS persists, hard-refresh (Ctrl+F5). This release includes the original ZIP database, not any changes you have made locally since that ZIP. To preserve newer local data, back up and migrate your existing database and retain your media, or merge the source changes into your current Git branch. Never replace your live database blindly.
