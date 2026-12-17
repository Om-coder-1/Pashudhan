# Pashudhan

Pashudhan is a marketplace for cows and heifers, cow-milk dairy products, and farm equipment across India. It uses Django 5.2, SQLite, and server-rendered HTML with English, Marathi, and Hindi interfaces. One public account can switch between Buyer and Seller modes. The Administrator appoints Listing Reviewers, and listings require review before publication.

## Furnished release

The final shared visual theme applies to the public marketplace, product pages, account forms, operational workspaces, orders, conversations and listing/review workflows. The focused listing studio keeps four steps, live preview, saved addresses and the original validation. See [release notes](docs/FURNISHED_RELEASE.md) and [production configuration](docs/DEPLOYMENT.md).

## Run on Windows with PowerShell

Extract the ZIP. In VS Code, open the extracted folder containing `manage.py` and run:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_admin
.\.venv\Scripts\python.exe manage.py runserver
```

Open <http://127.0.0.1:8000/>. Stop the server with Ctrl+C. Use `py -0p` to list installed Python versions. Python 3.11 or later is required.

Run `python manage.py check` and `python manage.py test` with the project's virtual-environment interpreter to verify the installation.

### Set up your first accounts

1. Use the credentials you chose in `bootstrap_admin` to sign in through **Staff access → Administrator sign in**.
2. In the Administrator dashboard, invite a Listing Reviewer. In local mode the invitation link prints in the Django terminal. Configure SMTP to send the invitation by email.
3. Create a marketplace account from **Create account**. Switch to **Seller mode** from the Buyer/Seller control in the workspace header.
4. Submit your first listing and use the reviewer account to approve it. The catalog starts empty and publishes eligible, approved listings as they become available.

## Linux or macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py bootstrap_admin
python manage.py runserver
```

- [Architecture and permissions](docs/ARCHITECTURE.md)
- [SRS traceability](docs/TRACEABILITY.md)
- [Deployment, localization, and backups](docs/DEPLOYMENT.md)
- [Verification report](docs/TESTING.md)

Local development covers marketplace and moderation workflows. Public hosting, live email delivery, and real-world trading approvals require operator setup and review.

## Signup and India-wide maps

Sign up with your name, email, mobile number and password. Signup takes you into Buyer mode. Select **Start selling** or **Seller mode** to create a listing with the same account. Email confirmation is deferred. To change that for future rollout, set `REQUIRE_EMAIL_VERIFICATION=1` and configure email delivery.

Under **Your location**, select **Choose location on map**. Search for a town, district or six-digit PIN, or use **Use my location** to request browser GPS access. You can click the map or move the pin. Review the state, district, town, taluka and PIN fields, then add a house, farm name, or landmark as needed. You can also set your location later from **Profile**.

The same picker is available for saved delivery addresses, cow, dairy and equipment listing forms, reviewer-assisted listing forms, cow purchase requests and inspections, and one-time delivery addresses at checkout. Public listing pages show the approximate area. Orders store delivery and pickup snapshots. Exact pickup information is shared with the buyer after seller acceptance.

Use state and district filters in the Marketplace. The catalog map shows approximate pins for listings on the current page. The delivery system matches the product’s state and permitted delivery districts. Listing Reviewer approval is required before publication.

By default, map tiles come from OpenStreetMap and address lookup sends only rounded area coordinates to public Nominatim. The exact pin is saved in the application. Area lookup can return the locality, district, taluka and PIN code where available. Exact street lookups require a configured private or approved geocoder. Internet access is required for external tiles and address lookup. The forms also accept edited or manually entered address fields.

## Start with a fresh database

Extract into a new folder and follow the setup commands above. Keep any previous installation in its own folder. If you configured `DATABASE_PATH`, `DATABASE_ENGINE`, or `MEDIA_ROOT` through environment variables, point them to fresh storage before starting this installation.

## Live marketplace updates

The backend records real user actions in the configured database. Open catalog, dashboard, queue, order, cow request, conversation, and notification pages check for updates about every eight seconds while visible. The browser keeps unsent messages and in-progress forms while refreshing nearby information. Checkout supports direct payment at pickup or cash on delivery where eligible.

## Listing and purchase workflow

1. In Seller mode choose cows, dairy products or farm equipment.
2. Complete the four steps: **What are you selling?**, **Tell us about it**, **Price and location**, **Check your listing**. Structured choices generate a title and description locally on the server. Optional notes are limited to 150 characters.
3. Cow/heifer submissions need front, left, right and rear photos, plus up to two extras. Dairy accepts 1-3 photos; equipment accepts 1-5. Old product revisions above the new limits retain existing images but cannot add more without reducing the final count. JPEG, PNG and WebP are normalized server-side; supported browsers compress large mobile photos.
4. **Save Draft** works with no price, location or photographs. Resume from the seller dashboard. Drafts and photos are private, independent of approved listings. Saving a working draft does not hide an approved listing. Actual submission creates the moderated revision under the existing visibility policy.
5. Generate the preview, confirm ownership/accuracy and submit. An independent reviewer must approve every category. Cow approvals require six visual checks. Reviewers can request individual photo replacements and other corrections.
6. Buyers reserve integer selling units. A 500 ml unit at INR 30 costs INR 60 for two units, reserving exactly two units. Pickup orders require private collection instructions before confirmation when missing; cow handover requires a scheduled inspection.

| Category  | Normal questions                                                                                                                                                                                                                                               |
| --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cow       | Cow/heifer, breed including unknown, approximate or exact age, milk status, optional known yield, structured seller-declared health, price and general location. Veterinary documents, exact age, colour, ear tag and written sale reasons are not compulsory. |
| Dairy     | Product, loose/packaged, measurement and amount per selling unit, stock, applicable dates/storage and collection/delivery. Fresh milk has collection date, session and treatment, not a fabricated expiry or commercial batch requirement.                     |
| Equipment | Type, condition, working status, known damage, price, stock and location. Brand/model/invoice are optional. Known problems require a selection or brief explanation.                                                                                           |

State, district and village/town are required on submission; PIN, precise address, map and GPS are optional. Technical GPS metadata is hidden. Exact pickup locations and private records are never part of generated public content.

Fresh milk availability lasts at most `fresh_milk_hours` (SiteSetting; default 12, capped at 24), ending no later than midnight Asia/Kolkata. This is marketplace availability, **not a food-safety shelf life**. Sellers explicitly refresh date and stock; no daily stock replenishment occurs. Refresh cannot alter reviewed price/product/safety declarations, and unresolved reservations block batch refresh. Existing order snapshots retain their original window. Run `manage.py maintain_market` regularly; purchasing checks expiry immediately even between maintenance runs.

Regulatory applicability remains separate and unknown unless established; creating a dairy listing no longer sets an automatic exemption.

See [field audit](docs/LISTING_FIELD_AUDIT.md), [implementation and requirement report](docs/LISTING_REDESIGN_REPORT.md), and [verification](docs/TESTING.md).

### Cow photograph review

Cow photo slots are seller declarations, not automatic angle recognition. Reviewers must visually confirm all four angles, the same animal and clarity before approval. Request changes with the specific replacement angles and explanatory remarks; sellers can replace individual images without re-entering details. Drafts may have incomplete photographs. Identical normalized file content is rejected using SHA-256. Cover defaults to a side view.

Migrations leave legacy images unlabelled and approved listings unchanged. Edited cow listings must satisfy the new workflow on resubmission; unwanted legacy images must be explicitly removed from the new revision. Historical revisions and files are preserved. No paid recognition service is used.

## Professional UI refresh

See [docs/UI_REFRESH.md](docs/UI_REFRESH.md) for the updated design, run instructions and test limitations.

## Listing Studio release
See [docs/STUDIO_RELEASE.md](docs/STUDIO_RELEASE.md) for the A+B listing wizard, reusable map location, reviewer and buyer updates, and test limitations.

## Commerce workflow upgrade

See [Commerce release notes](docs/COMMERCE_RELEASE.md) and [test results](docs/COMMERCE_TEST_RESULTS.txt). Back up existing database/media before applying migrations 0019 and 0020. Schedule `python manage.py maintain_market` for expiry processing.

## Workspace polish release
See [POLISHED_RELEASE.md](docs/POLISHED_RELEASE.md) for the latest upgrade instructions and test scope.
