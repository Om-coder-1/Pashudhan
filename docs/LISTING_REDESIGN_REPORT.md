# Listing redesign implementation report

## Scope and preserved behavior

The existing Django/SQLite/server-rendered application now has category-specific, four-step listing wizards. This is not a replacement project or frontend-only mockup. Buyer/Seller modes, administrator ownership, reviewer appointment, independent approval, private evidence, transaction locking and historical records are retained.

## Requirement traceability (all 21 sections)

| Prompt section | Implementation and verification |
| --- | --- |
| 1. Farmer-first objective | Visual native choice cards, optional detail disclosure, numeric inputs, saved location, no compulsory advertisement prose. Automated desktop/mobile flows exercised. The 1-2 minute human usability target still requires representative farmer testing. |
| 2. Existing architecture | Existing models/forms/views/services, account permissions, map integration, transactions, maintenance, templates, scripts and translations inspected and integrated without changing the stack. |
| 3. Initial audit | [Field audit](LISTING_FIELD_AUDIT.md) records pre-change model fields, visible/required status, dependencies and proposed treatment. |
| 4. Common rules | Server-generated content; account-derived seller; ownership confirmation; required general location/price; optional PIN, address, map and 150-character note. Private pickup instructions required before pickup order confirmation if absent. |
| 5. Cows | Full supported breed set plus unknown, cow/heifer, separate approximate age range/exact months, lactation and nullable yield, structured seller-declared health and short conditional disclosures, unknown vaccination. Optional colour, pregnancy, weight, feeding, tag, vet date, reason and negotiability. |
| 6. Dairy | Structured product codes; loose/packaged conditions; Decimal amount per selling unit plus integer stock; fresh-milk collection/session/treatment and configurable confirmed marketplace availability; no fabricated expiry or automatic regulatory exemption. Packaged brand/ingredients/dates validated. |
| 7. Equipment | Illustrated type choices, condition, working status and damage declarations; meaningful problem choices or short Other explanation; optional brand/model/specifications and invoice/warranty declarations. Irrelevant power/capacity answers are cleared from new revisions. |
| 8. Content generation | `listing_content.py` generates local translated content from structured declarations, preserving language and historical originals. Existing custom content requires explicit opt-in before replacement. Notes remain separate. |
| 9. Guided UI | Four labelled steps, Back/Continue, server-generated preview, draft actions, responsive layout, native keyboard controls, visible focus, reduced-motion support, server-rendered no-JS fallback. Browser tests cover 320/360/390/412/1280 px. |
| 10. Photos | Four cow slots, animal-side illustrations, camera/gallery, previews, replacement/removal, progress, extras, separate cover identity. Stable required angles plus EXTRA and unassigned legacy state. Normalized hashing, retained-image checks, unique mandatory angles, legacy assignments, durable draft uploads, safe orphan cleanup. Dairy 1-3/equipment 1-5 with legacy retention. |
| 11. Location | Profile-prefilled summary, saved-location action, editable location disclosure and existing optional map. Hidden technical metadata; precise locations stay private. No GPS permission needed. |
| 12. Drafts | Owner-scoped JSON drafts and private images allow missing required answers without fake prices/dates. Resume/delete/last-saved/step tracking; unique active draft constraints and idempotent submitted tokens. Approved source remains public until actual submission. Assisted drafts remain author-scoped. |
| 13. Moderation | All categories require independent review. Six saved cow visual checks enforced only for approval. Predefined correction reasons, specific replacement views, preserved prior revisions and explicit field differences. No automatic model-field exposure. |
| 14. Dependent pages | Shared cards/detail/gallery feed home, catalog, favourites and stores. Comparison handles approximate/unknown age. Cart/order units and order availability snapshots are explicit. Search covers structured codes, translated product/equipment names, brand and location. Age, lactation, yield, unit and working-status filters updated. |
| 15. Backend consistency | Shared rules, structured choices, form/model/service checks and normalized conditional answers. Stored photos revalidated at submission/approval. `availability.py` is shared by public eligibility and transaction freshness rules. |
| 16. Migration safety | Consistent local backup made before schema changes. Additive migrations tested on a separate populated copy; SQLite integrity and historical table counts matched. Fresh test databases also migrate successfully. No real records were seeded or deleted. |
| 17. Languages | English source plus compiled Hindi/Marathi catalogs for wizard choices, content templates, controls, validation and review. Language switching saves the active draft/photos first, preserves progress and avoids known POST-only action URLs. |
| 18. Validation/errors | Required/conditional/contradictory answers, prices, quantities, dates, unit compatibility, photo content/limits, ownership, eligibility, review independence, reservations and source revision checked. Errors retain draft answers and valid photos. |
| 19. Testing | Existing account/marketplace/concurrency tests retained and adapted; new category, draft, photo, freshness, legacy, privacy and real-browser tests added. See [test report](TESTING.md). |
| 20. Deliverables | Implemented code, migrations, field audit, this report, updated architecture/README/testing and translation build tooling. |
| 21. Constraints | No React/Node replacement, paid AI, direct publication, compulsory veterinary/invoice upload, fake listing values, real-data reset or permission-system replacement. |

## Field changes

- Removed from ordinary manual entry: title, long description, technical GPS metadata, generic cow upload, long compulsory health/sale-reason prose, commercial batch/licence identifiers and irrelevant equipment technical paragraphs.
- Optional: exact cow age, milk yield when unknown, colour, weight, tag, pregnancy details, vaccination declaration, vet date, feeding/reason, PIN, precise address, map, equipment brand/model/specs/invoice/warranty and short seller note.
- Conditional: lactating-cow yield; known health/damage problem; Other explanations; fresh-milk date/session/treatment; packaged dairy brand/ingredients/dates; relevant powered-equipment specifications.
- Automatic: title/description, seller association, listing and revision identifiers, status/time metadata. Original custom content is not silently overwritten.
- Added: structured cow age/health/feeding/reason fields; dairy product/date/session/treatment/storage fields; equipment type/working/damage/problem/specification declarations; revision generated/structured flags and seller note; draft/photo models; review correction reasons; current milk availability and immutable order unit/date/deadline snapshots.

## Files created

- `market/listing_choices.py`, `listing_rules.py`, `listing_forms.py`, `listing_content.py`, `listing_presentation.py`, `drafts.py`, `availability.py`.
- `market/test_listing_redesign.py`, `market/test_listing_browser.py`.
- `market/migrations/0015_*.py` through `0018_*.py`.
- `templates/market/wizard_field.html`, `market/templates/market/choice_option.html`.
- `static/css/listing-wizard.css`, `static/js/listing-wizard.js`.
- `scripts/listing_translations.tsv`, `scripts/compile_listing_translations.py`, `requirements-dev.txt`.
- `docs/LISTING_FIELD_AUDIT.md`, this report.

## Files modified

- `market/models.py`, `forms.py`, `views.py`, `services.py`, `tests.py`, `management/commands/maintain_market.py`.
- `accounts/views.py`, `config/urls.py`.
- Listing editor, cow photo, reviewer/gallery, seller/reviewer dashboard, listing detail/card/gallery, comparison, catalog, cart and order templates.
- `static/cow-photos.js`, `static/css/site.css`, `scripts/browser_smoke.py`.
- Hindi and Marathi `django`/`djangojs` PO/MO catalogs, README, architecture/testing/traceability documentation and `.gitignore`.

## Migrations

- **0015:** additive structured fields, draft models, nullable dairy expiry/regulatory applicability, inventory/order availability, review reasons and required-angle uniqueness adjustment.
- **0016:** one active category/source draft per author constraints.
- **0017:** explicitly optional EXTRA1/EXTRA2 codes normalize to EXTRA; unassigned legacy angles are untouched.
- **0018:** translated unknown-breed label.

Backup: `db.before-listing-redesign.sqlite3`. Isolated migration test: `db.redesign-migration-test.sqlite3`. Both are ignored local files, not deployment artifacts. The original database was not deleted or flushed.

## Operational commands (PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate --plan
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe scripts/compile_listing_translations.py
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe scripts/browser_smoke.py
.\.venv\Scripts\python.exe manage.py runserver
```

Run `manage.py maintain_market` regularly through the deployment's existing scheduler. No automation was created by this implementation. Public purchase eligibility enforces freshness even if maintenance has not yet run.

## Product decisions and verification limits

- The 12-hour/default, midnight-capped milk window is an operational marketplace window, not an invented universal safe-storage period. An operator can change `SiteSetting.fresh_milk_hours` (maximum effective 24). Product-specific safety and regulatory applicability remain a separate verification responsibility; unknown is not an exemption.
- Browser automation uses generated test images and cannot verify real cow angles, animal identity or image truth. The assigned human review is mandatory.
- Real handset camera hardware, production hosting/SMTP, external map-provider uptime and representative-farmer completion time are not certified by local browser tests. Existing maps remain optional and offline/manual entry works.
- Existing seller-written free text and historical private documents are preserved. The new workflow does not infer medical or equipment declarations from old prose.
