# Pashudhan professional UI refresh

## Source and preservation

This release updates the existing Django application in `Pashudhan(1).zip`, the newest full archive found with the established `accounts`, `market`, and `config` applications. The other newer small ZIP identified was a different simplified application, not used as the baseline. Changes are integrated into Django templates, styles, navigation context, and listing presentation, rather than a separate static prototype. The original `db.sqlite3` and media are retained; the main SQLite database is byte-for-byte identical to the source. No schema migration was introduced. Bundled Windows virtual environment, local `.env`, plaintext credential note, historical backup databases, compiled Python cache and old QA screenshots are excluded from the release. Keep your own `.env` and local environment private.

## Design and workflow

- Original public homepage hero and category photographs retained, with updated typography, integrated search, stronger CTAs, balanced category cards, reviewed listing badges, how-it-works section, and footer.
- Separate public shell and authenticated workspace shell. The public navigation and footer do not appear inside the buyer, seller, reviewer, and administrator workspaces. Account, language, notifications, buyer/seller switch, and return-to-home action are consolidated in the workspace header.
- Seller overview uses database-backed listing, review, offer, order and transaction counts. Dedicated category selection and listing management screens use the existing seller route; drafts and status filters live in My listings. Seller actions on listing detail pages are preserved.
- Buyer dashboard uses actual cart, favourite, order, and cattle request counts. Authenticated buyer marketplace, saved listings, compare, cart, orders and messages use role navigation. Guest marketplace remains public.
- Four-step wizard: product details, photographs, price and location, and check listing. All four mandatory cow angles and submission checks are retained. Photo examples are illustrative crops from the approved generated design references, not actual seller photographs; a reviewer still must validate the uploaded angles. One save-draft action; local text recovery is retained and unsaved changes are displayed. Uploads are persisted when saving a draft or submitting; this version does not introduce background server autosave.
- Shared design system applies to account, reviewer, admin, checkout, order, transaction, message, catalogue, and detail templates. Existing security and backend business rules remain in place. New UI wording has Hindi and Marathi translation entries.
- The public listing badge describes listing review, not independent verification of animal health or seller identity. No fabricated inventory, statistics, or payments were added.

## Verification

- Django system check: passed.
- Existing account, market and listing-redesign test suite: 55 passed.
- Additional UI navigation and wizard regression tests: 2 passed.
- Original database SHA-256 checked against source archive: identical.
- Offline browser layout review: rendered server-generated HTML and actual local CSS/assets; checked 320, 360, 390, 768, 1024 and 1440 px across homepage, marketplace, dashboards, sign-in and the photograph step. These offline render checks do not exercise server requests or the complete JavaScript workflow.
- Full Playwright live-server test could not run in the supplied environment because Chromium blocked localhost navigation (`ERR_BLOCKED_BY_ADMINISTRATOR`). The browser regression scenario has been updated for the revised form step order. Run it locally using `python manage.py test market.test_listing_browser` after installing development requirements and Playwright Chromium.
- Production SMTP, real-world camera capture on physical phones, and external network/map services have not been verified. No new OTP integration or payment gateway was introduced; the authentication and transaction system in the source archive is preserved.

## Run on Windows

Extract into a new folder; do not overwrite your active project without a backup. From the extracted `Pashudhan` folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver
```

Open `http://127.0.0.1:8000/`. If using your previous SMTP or production settings, copy your own existing `.env` to the new project folder rather than committing it. If your local Codex branch contains changes made after the source archive, merge these UI changes into that branch instead of replacing it blindly.
