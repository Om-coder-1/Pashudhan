# Architecture and permissions

`accounts` handles identity, profiles, verification, reviewer invites, session modes, and saved addresses. `market` contains marketplace models, forms, views, and transaction services. `config` holds routing, settings, and middleware. Django templates render authorized data and JavaScript enhances navigation, photo previews, and receipt printing.

## Entity relationships

```mermaid
erDiagram
    USER ||--o| PROFILE : has
    USER ||--o{ ADDRESS : saves
    USER ||--o| SELLER_VERIFICATION : submits
    USER ||--o{ ACCOUNT_TOKEN : receives
    USER ||--o{ LISTING : owns
    LISTING ||--o{ REVISION : versions
    REVISION ||--o{ LISTING_IMAGE : displays
    REVISION ||--o{ EVIDENCE : protects
    REVISION ||--o{ REVIEW : receives
    LISTING ||--|| INVENTORY : tracks
    INVENTORY ||--o{ STOCK_MOVEMENT : records
    USER ||--o{ CART_ITEM : selects
    CHECKOUT ||--o{ ORDER : groups
    USER ||--o{ ORDER : participates
    ORDER ||--|{ ORDER_ITEM : contains
    ORDER ||--|| PAYMENT : tracks
    LISTING ||--o{ COW_REQUEST : receives
    COW_REQUEST ||--|{ OFFER : records
    LISTING ||--o{ CONVERSATION : provides_context
    CONVERSATION ||--o{ MESSAGE : contains
    USER ||--o{ NOTICE : receives
    USER ||--o{ CASE : files
    LISTING ||--o{ RATING : receives
```

Cow, dairy, and equipment details use separate one-to-one revision records. An issued order stores immutable line and address snapshots. The database enforces one Administrator, one active hold per cow, and one rating per qualifying transaction source. Conditional stock updates guard inventory against concurrent purchases. The service commits checkout and its stock movements together. Direct payments are recorded as acknowledgements.

## Roles and routes

| Route | Access |
| --- | --- |
| `/`, `/market/` | Public approved and available listings. |
| `/accounts/` | Public sign-in, signup, and recovery. Profile and addresses are account-scoped. `POST /accounts/mode/` is limited to marketplace users. |
| `/buyer/`, `/seller/` | Marketplace user in the corresponding mode. Email confirmation is deferred by default and can be enabled through settings. Eligible marketplace accounts submit listings directly for review. A seller restriction blocks publication. |
| `/orders/<id>/`, `/cow-requests/<id>/` | Relevant parties or Administrator oversight. Transaction actions require the relevant party and mode. |
| `/reviewer/` | Listing Reviewer. Private supporting evidence is restricted to assigned reviews and assisted drafts. |
| `/admin-panel/` | Administrator. Manage accounts, review assignments, moderation, cases, ratings, reports, and settings. |
| `/messages/`, `/notifications/`, `/support/` | Authorized participant, owner, or case reviewer as applicable. |
| `/media/` | Public approved photos or authorized private access. Evidence access is audited. |

New marketplace sessions start in Buyer mode. The mode switch updates the session and keeps the same user ID. A material listing edit creates a private revision. A reviewer cannot approve a listing they helped author. Disputes preserve active reservations until an authorized resolution. Both participants have to confirm cow handover after the scheduled inspection.

## Reference workflow

Listing data is versioned. A new seller submission creates a pending review task for the current revision. Editing a listing creates a replacement task and invalidates the previous pending decision. Only an active, authorized Listing Reviewer can approve the current revision. Administrator controls assign review tasks and moderate visibility.

Product orders reserve inventory by quantity. Cow offers reserve the unique animal. Messages are listing-scoped, and the administrator inquiry table shows participants and activity timestamps. Private message bodies remain available to their participants through the conversation page.

## Guided listing redesign

`ListingDraft` is an owner-scoped working copy with a UUID, JSON answers, language, saved step, source revision and submission marker. `DraftPhoto` stores normalized private media. Unique open-draft constraints plus row locks prevent duplicate working copies; the submitted marker makes repeated token submissions idempotent. Incomplete drafts never create fake-price revisions or review tasks. Deleted drafts are soft deleted; orphan temporary media older than 30 days is cleaned only if no draft or historical revision references it.

`listing_choices.py`, `listing_rules.py`, `listing_forms.py`, `listing_content.py` and `listing_presentation.py` separate stable codes, shared validation, UI, local generation and explicit privacy-aware presentation. Stored revisions are rechecked at submission and approval. Old custom content is preserved unless the seller explicitly opts into regeneration.

`availability.py` distinguishes fresh milk's confirmed marketplace availability from seller-declared expiry, listing validity and actual stock. Inventory carries current availability; OrderItem snapshots unit/date/deadline. Cart/checkout use the public eligibility query; order transitions and maintenance check the captured deadline.

Buyer/Seller modes, administrator appointment, reviewer independence, evidence access controls, CSRF and transaction locking remain unchanged.
