# SRS v1.1 traceability

The SRS is supplemented by the implementation brief’s saved addresses, verified purchase reviews, CSV reports, and detailed seller forms. Both use one marketplace identity with separate Buyer and Seller dashboards.

| Requirement | Implementation | Verification |
| --- | --- | --- |
| FR-01–04a | Singleton Administrator, Reviewer invitations, optional email confirmation and password lifecycle, account modes, profile and addresses | Account, role, and browser signup tests |
| FR-05–06 | Draft revisions, review assignments, assisted drafts, corrections, appeals, independent approval and suspension | Listing visibility and review workflow tests |
| FR-07–09 | Reference cow listing fields and photos; simplified dairy and equipment fields with stock, dairy expiry and fulfilment | Per-category form, upload and expiry tests. Equipment uses a shared equipment schema. |
| FR-10 | Catalog, search, filters, favourites, and cow comparison | Search, filter, and comparison tests |
| FR-11 | Cow inspection request, offer, reservation, inspection and dual handover | Sequential and competing cow reservation tests |
| FR-12–14 | Seller-grouped checkout, stock, order snapshots, payment acknowledgements, and separate dashboard views | Checkout, idempotency, mode and stock tests |
| FR-15–16 | Reviewer queue and decision history; Administrator accounts, audit, CSV, moderation and settings | Reviewer assignment, permissions and export tests |
| FR-17–19 | Private messaging, localized notifications, case tracking, disputes and resolutions | Conversation and case tests |
| FR-20–21 | Responsive UI, English, Marathi, Hindi, local imagery and accessible form controls | Localization tests and Chromium smoke |
| FR-22–23 | Relational schema, migrations, service transactions, constraints and scoped routes | SQLite and PostgreSQL tests |
| FR-24–25 | CSRF, session invalidation, rate limiting, restricted evidence, female-only cow listings and food expiry | App security and marketplace workflow tests |
| FR-26–27 | Fresh deployment setup, automated tests and reproducible source ZIP | See the verification report |
| Purchase ratings | One eligible buyer review per completed transaction item or cow request. Staff moderate visibility. | Transaction and rating tests |

Location forms and marketplace filters support all Indian states and union territories. Live payment gateways and external shipping, regulatory, veterinary and identity verification integrations require separate work. Production compliance and accessibility certification have not been assessed.

The map update adds scoped coordinates to profiles, saved addresses, listing revisions, order snapshots, cow requests, and inspection appointments. Device-side map actions use a CSRF-protected Django reverse lookup and preserve exact pins separately from public listing areas.

The default signup flow signs the member in immediately without creating a verification token. Existing unverified accounts can use marketplace actions under the same policy. Explicit seller restrictions and reviewer approval remain enforced.

The 21-section listing redesign supersedes the previous cow-entry instructions. Cow submissions require four distinct labelled views and at most two extras. Dairy accepts 1-3 photos; equipment accepts 1-5, with legacy product-photo preservation. Structured category wizards, private incomplete drafts, deterministic content and explicit field presentation are integrated with existing moderation and transactions. See LISTING_REDESIGN_REPORT.md for section-by-section evidence.
