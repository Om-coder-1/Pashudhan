# Commerce workflow release

Based on Pashudhan Furnished Release. The original homepage and account/reviewer architecture are retained. This release includes schema migrations 0019 and 0020.

## Upgrade an existing installation

1. Stop the development/production server and back up the entire project, especially `db.sqlite3` and `media/`. For PostgreSQL, use a database backup instead.
2. Extract the new archive into a separate directory. If you have newer local data, copy your existing database and media into the extracted project (replace the packaged example database, and retain all existing media). Retain your own environment configuration/secrets; never publish them.
3. Create or reuse a compatible virtual environment, install `requirements.txt`, run `python manage.py migrate`, then `python manage.py check` and `python manage.py runserver` for local development. See DEPLOYMENT.md for production.
4. Existing reserved requests retain their former reservation deadline as a separate hold deadline. Previously scheduled inspections are not automatically treated as mutually confirmed or completed. Participants can review and agree on the appointment. Do not delete the database or reset migrations.
5. Schedule `python manage.py maintain_market` regularly (e.g. every minute) in production, with the same environment/database as the web application. Windows Task Scheduler or a Linux cron/service can run this command. It expires stale offers, temporary holds, eligible orders/listings and cleans old records. The marketplace also lazily releases overdue cattle holds. Monitor task failures.

## Cattle

- Submit an offer, negotiate, and accept a provisional price without automatically removing the cow from sale.
- Either participant can propose an inspection date (independent of a temporary hold). The other participant can accept or propose a new appointment. Both record inspection completion after the scheduled time.
- The buyer can request a temporary hold; the seller can reserve until an explicit deadline. Either party can release an eligible hold. Expired holds return to price agreement. Approved reserved cattle remain visible in search, but cannot be purchased by another buyer.
- Both parties confirm the purchase following inspection; the database enforces one exclusive hold per cow. Agree on pickup or seller-arranged transport, shared location, date and fee. Record actual direct payment, then both confirm handover. Completion marks the animal sold and closes competing requests.
- Before payment, an eligible cancellation releases the reservation; paid or handover-stage conflicts are handled through the existing dispute process. No online funds are held by Pashudhan.
- Transaction page provides current status, permitted next actions and error messages in context.

## Dairy and equipment

- Cart checkout and Buy Now preserve unrelated cart items. Choose eligible pickup/delivery, reuse saved addresses and record actual delivery fees from the approved listing. Delivery service districts are configured by the seller; this is not live routing or a carrier integration.
- Seller accepts, prepares, and marks the order ready for pickup or dispatched. Record agreed fulfilment time and instructions. Buyer confirms receipt; payment is acknowledged in the direct-payment workflow. Eligible unpaid cancellation restores inventory; paid or disputed fulfilment uses manual support.
- Listing wizard now includes fulfilment terms/fees/areas as appropriate to category. Existing review and publication rules remain.

## Marketplace and workspaces

Refined search header, category navigation, availability filtering, reserved badges, clearer reset/empty states; existing category filters retained. Buyer and seller dashboards include upcoming inspections and actionable transaction counts. Existing map and saved address features are retained.

## Verification and scope

69 server-side tests passed using the recovered Django runtime. Migrations applied successfully to a copy of the supplied SQLite database; SQLite integrity and foreign-key checks passed. The archive contains the migrated baseline database, not any newer data on a user's computer. Full live-browser QA could not be completed: Chromium navigation was blocked by environment policy, including attempted intercepted navigation. No real SMTP, GPS/map, payment, carrier or production hosting integration was verified. Transport and delivery status are participant-reported; returns/failed delivery disputes require support. Delivery areas are district-based, not a new routing/radius service. No new recent-search-history feature is included. New text may fall back to English where translations are not available. Review applicable livestock transportation and local trading rules before real-world use.
