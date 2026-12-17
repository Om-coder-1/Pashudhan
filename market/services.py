import hashlib
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from functools import wraps
from time import sleep

from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connection, transaction
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.security import email_is_eligible
from accounts.models import SellerVerification, User
from .availability import milk_deadline, expired_order_lines
from .forms import DETAIL_ACCESSORS, PhotosField
from .models import (
    AuditEvent, CartItem, Case, Category, Checkout, CowDetails, CowRequest, Evidence, Inventory, Listing,
    ListingImage, Notice, Offer, Order, OrderItem, Payment, Review, SiteSetting, StockMovement, public_listings,
)


class Conflict(Exception):
    pass


def retry_sqlite_contention(operation):
    @wraps(operation)
    def run(*args, **kwargs):
        for attempt in range(5):
            try:
                return operation(*args, **kwargs)
            except OperationalError as error:
                if connection.vendor != "sqlite" or connection.in_atomic_block or "locked" not in str(error).lower():
                    raise
                if attempt == 4:
                    raise Conflict(_("The marketplace is busy. Try again shortly.")) from error
                sleep(0.02 * 2 ** attempt)
    return run


def audit(actor, action, obj, note=""):
    AuditEvent.objects.create(actor=actor, action=action, entity=type(obj).__name__,
                              entity_id=obj.pk, note=note[:120])


def notice(user, event, label="", route=None, pk=None):
    link = reverse(route, args=[pk] if pk is not None else []) if route else ""
    Notice.objects.create(recipient=user, event=event, label=label, link=link)
    from django.conf import settings
    if settings.EMAIL_TRANSACTION_NOTICES and settings.PUBLIC_BASE_URL and user.email_verified and user.is_active and event in {
        "listing_approved", "listing_rejected", "listing_changes", "cow_request_created", "cow_request_update",
        "order_placed", "order_update", "payment_update", "new_assignment", "seller_verification_updated"
    }:
        from django.core.mail import send_mail
        import logging
        def send_update():
            try:
                subject = "Pashudhan — " + event.replace("_", " ").capitalize()
                url = settings.PUBLIC_BASE_URL + link if link else settings.PUBLIC_BASE_URL
                send_mail(subject, "You have a marketplace update. Sign in to view the details:\n" + url,
                          settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
            except Exception:
                logging.getLogger(__name__).warning("Could not send marketplace update email")
        transaction.on_commit(send_update)


def eligible_seller(user):
    return user.is_active and email_is_eligible(user) and user.role == User.Role.USER and (
        not SellerVerification.objects.filter(user=user, state__in=[
            SellerVerification.State.REJECTED, SellerVerification.State.SUSPENDED,
        ]).exists()
    )


def create_revision(actor, seller, category, form, detail_form, listing=None, consent="", submit=False):
    written_files = []
    try:
        with transaction.atomic():
            return _save_revision(actor, seller, category, form, detail_form, listing, consent, submit, written_files)
    except Exception:
        for file in written_files:
            file.storage.delete(file.name)
        raise


def _save_revision(actor, seller, category, form, detail_form, listing, consent, submit, written_files):
    # Lock the seller so two new cow listings cannot claim the same seller-specific tag.
    if category == Category.COW:
        seller = User.objects.select_for_update().get(pk=seller.pk)
    source = form.source
    if submit and not eligible_seller(seller):
        raise Conflict(_("This seller account is restricted. Contact support before submitting."))
    if listing:
        listing = Listing.objects.select_for_update(of=("self",)).select_related("current", "inventory").get(pk=listing.pk)
        if listing.current_id != source.pk or listing.state in {
            Listing.State.RESERVED, Listing.State.SOLD, Listing.State.SUSPENDED, Listing.State.ARCHIVED,
        }:
            raise Conflict(_("This listing cannot be edited in its current state."))
    else:
        listing = Listing.objects.create(seller=seller, category=category)
        Inventory.objects.create(listing=listing, on_hand=0)
    detail = detail_form.save(commit=False)
    if category == Category.COW:
        detail.tag = detail.tag.strip()
        if detail.tag and CowDetails.objects.filter(
            tag__iexact=detail.tag, revision__listing__seller=seller, revision__listing__current_id=F("revision_id"),
        ).exclude(revision__listing=listing).exclude(revision__listing__state__in=[
            Listing.State.SOLD, Listing.State.WITHDRAWN, Listing.State.EXPIRED,
        ]).exists():
            raise Conflict(_("This seller already has a listing for that cow ID."))
    revision = form.save(commit=False)
    if source:
        editable=set(form._meta.fields)
        for field in source._meta.concrete_fields:
            if field.name not in editable | {"id","listing","version","author","created_at","updated_at","frozen_at","proposed_quantity","map_point","title","description","structured","generated_content"}:
                setattr(revision,field.name,getattr(source,field.name))
    revision.listing = listing
    revision.author = actor
    revision.map_point = form.cleaned_data["map_point"]
    revision.version = source.version + 1 if source else 1
    revision.content_language = form.draft.language if getattr(form,"draft",None) else form.initial.get("content_language", "en")
    revision.structured = True
    revision.delivery = form.cleaned_data["delivery"]
    revision.pickup_available = form.cleaned_data["pickup_available"]
    revision.seller_consent = consent or (source.seller_consent if source else "")
    if source:
        revision.availability = source.availability
        revision.map_taluka = source.map_taluka
    if category == Category.COW:
        revision.proposed_quantity = 1
    else:
        revision.proposed_quantity = form.cleaned_data.get("quantity")
        if source and revision.proposed_quantity is None and listing.approved_id != source.pk:
            revision.proposed_quantity = source.proposed_quantity
    # Fulfilment settings belong to the reviewed revision, not editable order totals.
    revision.delivery_fee = form.cleaned_data.get("delivery_fee") or Decimal("0")
    revision.delivery_districts = form.cleaned_data.get("delivery_districts") or ""
    revision.service_area = form.cleaned_data.get("service_area") or ""
    from .listing_content import generate
    revision.title,revision.description = generate(revision,detail,category)
    revision.generated_content = True
    if source and not source.generated_content and not form.cleaned_data.get("regenerate"):
        revision.title,revision.description=source.title,source.description
        revision.generated_content=False
    revision.save()
    detail.revision = revision
    detail.save()
    retained = form.cleaned_data["retained_photos"]
    for position, image in enumerate(retained):
        ListingImage.objects.create(revision=revision, file=image.file.name, position=position, uploader=image.uploader, angle=image.angle, content_hash=image.content_hash)
    for position, photo in enumerate(form.cleaned_data["photos"], start=len(retained)):
        image = ListingImage(revision=revision, position=position, uploader=actor, angle=getattr(photo, "angle", ""))
        image.file.save(photo.name, photo, save=False)
        written_files.append(image.file)
        image.save()
    if category == Category.COW:
        images = list(revision.images.all())
        hashes = []
        for image in images:
            with image.file.open("rb") as content:
                image.content_hash = hashlib.sha256(content.read()).hexdigest()
            hashes.append(image.content_hash)
            image.save(update_fields=["content_hash"])
        if len(hashes) != len(set(hashes)) or len(images) > 6:
            raise Conflict(_("Use distinct photographs, with at most six cow photos."))
        cover = form.cleaned_data.get("cover")
        retained_cover = next((p for p in retained if str(p.pk)==cover),None)
        chosen = next((p for p in images if retained_cover and p.file.name==retained_cover.file.name),None) if cover else next((p for p in images if p.angle in {"LEFT","RIGHT"}),None)
        if chosen:
            images.remove(chosen)
            images.insert(0, chosen)
            for position, image in enumerate(images):
                image.position = position
                image.save(update_fields=["position"])
    if category != Category.COW:
        retained_cover=next((p for p in retained if str(p.pk)==form.cleaned_data.get("cover")),None)
        if retained_cover:
            images=list(revision.images.all())
            images.sort(key=lambda p:p.file.name!=retained_cover.file.name)
            for position,image in enumerate(images):
                image.position=position
                image.save(update_fields=["position"])
    if source:
        for proof in source.documents.all():
            Evidence.objects.create(revision=revision, file=proof.file.name, kind=proof.kind, uploader=proof.uploader)
    listing.current = revision
    listing.state = Listing.State.DRAFT
    listing.save(update_fields=["current","state","updated_at"])
    if source:
        response = form.data.get("correction_response", "").strip()[:1500]
        if response:
            Review.objects.filter(revision=source).exclude(decision="").update(seller_response=response)
    audit(actor, "revision_created", listing, f"revision {revision.version}")
    if submit:
        submit_listing(listing, actor)
    return listing


def check_revision_ready(listing, revision):
    if not 1 <= revision.images.count() <= PhotosField.maximum:
        raise Conflict(_("Add between 1 and 12 photos before submitting."))
    if listing.category != Category.COW:
        from .listing_choices import PHOTO_LIMITS
        images=list(revision.images.all())
        if len(images)>PHOTO_LIMITS[listing.category]:
            previous=listing.revisions.filter(version__lt=revision.version).order_by("-version").first()
            legacy_names=set(previous.images.values_list("file",flat=True)) if previous else set()
            if revision.structured and any(image.file.name not in legacy_names for image in images):
                raise Conflict(_("Remove extra photographs before adding new ones."))
    if listing.category == Category.COW:
        images = list(revision.images.all())
        if not 4 <= len(images) <= 6 or not {"FRONT", "LEFT", "RIGHT", "REAR"} <= {p.angle for p in images}:
            raise Conflict(_("Add all four required cow views and at most two additional photographs."))
        hashes = []
        for image in images:
            with image.file.open("rb") as content:
                hashes.append(hashlib.sha256(content.read()).hexdigest())
        if len(hashes) != len(set(hashes)):
            raise Conflict(_("Use a different photograph for each view."))
    from .forms import normalized_photo
    from django.core.exceptions import ValidationError
    for image in revision.images.all():
        try:
            with image.file.open("rb") as stored:
                normalized_photo(stored)
        except (ValidationError, OSError):
            raise Conflict(_("A saved photograph could not be read. Please replace it."))
    if revision.structured:
        from .listing_rules import detail_errors
        detail = getattr(revision, DETAIL_ACCESSORS[listing.category])
        errors = detail_errors(listing.category, {f.name:getattr(detail,f.name) for f in detail._meta.fields})
        if not revision.consent or not all((revision.state,revision.district,revision.locality)) or revision.price <= 0:
            raise Conflict(_("Confirm ownership, price and general location before submitting."))
        if errors:
            raise Conflict(" ".join(str(message) for message in errors.values()))
    if listing.category == Category.DAIRY and revision.dairy.expiry and revision.dairy.expiry < timezone.localdate():
        raise Conflict(_("Expired food cannot be published."))



@transaction.atomic
def submit_listing(listing, actor):
    listing = Listing.objects.select_for_update(of=("self",)).select_related("seller","current").get(pk=listing.pk)
    revision = listing.current
    if not revision:
        raise Conflict(_("Only the current draft can be submitted."))
    if actor != listing.seller and (
        actor.role != User.Role.REVIEWER or revision.author_id != actor.pk or not revision.seller_consent
    ):
        raise PermissionDenied
    if listing.state in {Listing.State.SUBMITTED, Listing.State.IN_REVIEW}:
        return
    if listing.state != Listing.State.DRAFT:
        raise Conflict(_("Only the current draft can be submitted."))
    if not eligible_seller(listing.seller):
        raise Conflict(_("This seller account is restricted. Contact support before submitting."))
    check_revision_ready(listing, revision)
    Review.objects.create(revision=listing.current)
    listing.state = Listing.State.SUBMITTED
    listing.save(update_fields=["state","updated_at"])
    audit(actor, "listing_submitted", listing)
    for reviewer in User.objects.filter(role=User.Role.REVIEWER, is_active=True):
        notice(reviewer, "listing_submitted", listing.current.title, "reviewer_dashboard")


def lock_review(review):
    listing_id = Review.objects.values_list("revision__listing_id", flat=True).get(pk=review.pk)
    listing = Listing.objects.select_for_update(of=("self",)).select_related("seller").get(pk=listing_id)
    return Review.objects.select_for_update(of=("self",)).select_related("revision").get(pk=review.pk), listing


@transaction.atomic
def assign_review(review, reviewer, actor):
    review, listing = lock_review(review)
    if review.decision or listing.current_id != review.revision_id or listing.state not in {Listing.State.SUBMITTED, Listing.State.IN_REVIEW}:
        raise Conflict(_("This review task is closed."))
    reviewer = User.objects.get(pk=reviewer.pk)
    if reviewer.role != User.Role.REVIEWER or not reviewer.is_active or not email_is_eligible(reviewer) or listing.revisions.filter(author=reviewer).exists():
        raise Conflict(_("Choose an active independent reviewer."))
    previous = Review.objects.filter(revision=review.revision, appealed=True).exclude(decision="").order_by("-decided_at").first()
    if previous and previous.assignee_id == reviewer.pk:
        raise Conflict(_("Assign the appeal to a different reviewer."))
    if actor.role == User.Role.REVIEWER and review.assignee_id not in {None, actor.pk}:
        raise Conflict(_("Another reviewer is assigned."))
    review.assignee = reviewer
    review.save(update_fields=["assignee","updated_at"])
    listing.state = Listing.State.IN_REVIEW
    listing.save(update_fields=["state","updated_at"])
    audit(actor, "review_assigned", listing, str(reviewer.pk))


@transaction.atomic
def decide_review(review, reviewer, data):
    review, listing = lock_review(review)
    revision = review.revision
    reviewer = User.objects.get(pk=reviewer.pk)
    if not reviewer.is_active or not email_is_eligible(reviewer) or reviewer.role != User.Role.REVIEWER or review.assignee_id != reviewer.pk or listing.revisions.filter(author=reviewer).exists():
        raise PermissionDenied
    if listing.current_id != revision.pk or review.decision or listing.state != Listing.State.IN_REVIEW:
        raise Conflict(_("This review task is closed."))
    decision = data["decision"]
    if decision not in Review.Decision.values:
        raise Conflict(_("Select a valid review decision."))
    notes = data.get("notes", "").strip()
    if decision != Review.Decision.APPROVED and len(notes) < 6:
        raise Conflict(_("Explain the rejection in at least 6 characters."))
    if decision == Review.Decision.APPROVED:
        if listing.category == Category.COW and set(data.get("photo_checks", [])) != {"FRONT", "LEFT", "RIGHT", "REAR", "SAME", "CLEAR"}:
            raise Conflict(_("Visually confirm all six photograph checks before approving."))
        if data.get("replacement_angles"):
            raise Conflict(_("Request changes for photographs requiring replacement."))
        if not eligible_seller(listing.seller):
            raise Conflict(_("Approval requires an eligible seller."))
        check_revision_ready(listing, revision)
        previous_batch = listing.approved.dairy.batch if listing.approved_id and listing.category == Category.DAIRY else None
        if previous_batch and previous_batch != revision.dairy.batch and revision.proposed_quantity is None:
            raise Conflict(_("Set replacement stock for the new dairy batch."))
        inventory = listing.inventory
        if listing.category == Category.DAIRY and revision.dairy.product_code == "MILK":
            if inventory.reserved:
                raise Conflict(_("Resolve existing reservations before changing the reviewed milk listing."))
            try:
                inventory.available_until=milk_deadline(revision.dairy.collection_date)
            except ValueError as error:
                raise Conflict(str(error))
            inventory.collection_date=revision.dairy.collection_date
            inventory.availability_confirmed_at=timezone.now()
            inventory.save(update_fields=["available_until","collection_date","availability_confirmed_at"])
        if revision.proposed_quantity is not None:
            if revision.proposed_quantity < inventory.reserved or (
                inventory.reserved and previous_batch and previous_batch != revision.dairy.batch
            ):
                raise Conflict(_("Resolve existing reservations before replacing the batch or stock."))
            adjust_stock(inventory, revision.proposed_quantity - inventory.on_hand, 0, "approval", f"approval:{review.pk}")
            inventory.refresh_from_db()
        listing.approved = revision
        listing.expires_at = timezone.now() + timedelta(days=SiteSetting.number("listing_days", 90))
        listing.state = Listing.State.PUBLISHED if inventory.on_hand > inventory.reserved else Listing.State.OUT_OF_STOCK
        revision.frozen_at = timezone.now()
        revision.save(update_fields=["frozen_at"])
    else:
        listing.state = Listing.State.CHANGES if decision == Review.Decision.CHANGES else Listing.State.REJECTED
    listing.save(update_fields=["approved","expires_at","state","updated_at"])
    review.correction_reasons = data.get("correction_reasons", [])
    review.photo_checks = data.get("photo_checks", [])
    review.replacement_angles = data.get("replacement_angles", [])
    review.decision = decision
    review.notes = notes
    review.checklist = data.get("checklist", False)
    review.internal_notes = data.get("internal_notes","")
    review.decided_at = timezone.now()
    review.save(update_fields=["correction_reasons","photo_checks","replacement_angles","decision","notes","checklist","internal_notes","decided_at","updated_at"])
    audit(reviewer, f"review_{decision.lower()}", listing)
    notice(listing.seller, {"APPROVED":"listing_approved","CHANGES":"listing_changes","REJECTED":"listing_rejected"}[decision],
           revision.title, "listing_preview", listing.pk)


@transaction.atomic
def appeal_listing(listing, actor, reason):
    listing = Listing.objects.select_related("current").get(pk=listing.pk)
    if listing.state not in {Listing.State.REJECTED, Listing.State.CHANGES} or listing.seller_id != actor.pk:
        raise Conflict(_("This decision cannot be appealed."))
    if not eligible_seller(actor):
        raise Conflict(_("This seller account is restricted. Contact support before appealing."))
    review = listing.current.reviews.exclude(decision="").order_by("-decided_at").first()
    if not review or listing.current.reviews.filter(appealed=True).exists():
        raise Conflict(_("This revision has already been appealed."))
    review.appealed = True
    review.seller_response = reason
    review.save(update_fields=["appealed","seller_response"])
    Review.objects.create(revision=listing.current)
    listing.state = Listing.State.SUBMITTED
    listing.save(update_fields=["state","updated_at"])
    audit(actor, "listing_appealed", listing)
    for admin in User.objects.filter(role=User.Role.ADMIN):
        notice(admin, "listing_appealed", listing.current.title, "admin_reviews")


def adjust_stock(inventory, on_hand, reserved, reason, reference):
    updated = Inventory.objects.filter(
        pk=inventory.pk, on_hand__gte=-on_hand, reserved__gte=-reserved,
    ).filter(on_hand__gte=F("reserved") + reserved - on_hand).update(
        on_hand=F("on_hand")+on_hand, reserved=F("reserved")+reserved, updated_at=timezone.now(),
    )
    if not updated:
        raise Conflict(_("Stock changed. Refresh the page and try again."))
    StockMovement.objects.create(inventory=inventory, on_hand_delta=on_hand, reserved_delta=reserved,
                                 reason=reason, reference=reference)


def sync_product_visibility(listing):
    if listing.state not in {Listing.State.PUBLISHED, Listing.State.OUT_OF_STOCK}:
        return
    inventory = Inventory.objects.get(listing=listing)
    state = Listing.State.PUBLISHED if inventory.on_hand > inventory.reserved else Listing.State.OUT_OF_STOCK
    Listing.objects.filter(
        pk=listing.pk, current_id=F("approved_id"), state__in=[Listing.State.PUBLISHED, Listing.State.OUT_OF_STOCK],
    ).update(state=state, updated_at=timezone.now())


@transaction.atomic
def set_stock(listing, actor, quantity, collection_date=None, availability_confirmed=False):
    import uuid
    listing = Listing.objects.select_for_update(of=("self",)).select_related("inventory","approved").get(pk=listing.pk)
    if listing.category == Category.COW or listing.seller_id != actor.pk or listing.state not in {
        Listing.State.PUBLISHED, Listing.State.OUT_OF_STOCK,
    } or not eligible_seller(actor):
        raise Conflict(_("Stock updates require an eligible seller and an approved product."))
    if listing.expires_at <= timezone.now() or (
        listing.category == Category.DAIRY and listing.approved.dairy.expiry and listing.approved.dairy.expiry < timezone.localdate()
    ):
        raise Conflict(_("An expired product must be reviewed before sale."))
    if listing.category == Category.DAIRY and listing.approved.dairy.product_code == "MILK":
        if not availability_confirmed:
            raise Conflict(_("Confirm that this quantity of milk is available today."))
        if listing.inventory.reserved:
            raise Conflict(_("Resolve existing milk reservations before refreshing availability."))
        try:
            listing.inventory.available_until=milk_deadline(collection_date)
        except ValueError as error:
            raise Conflict(str(error))
        listing.inventory.collection_date=collection_date
        listing.inventory.availability_confirmed_at=timezone.now()
        listing.inventory.save(update_fields=["available_until","collection_date","availability_confirmed_at"])
    adjust_stock(listing.inventory, quantity-listing.inventory.on_hand, 0, "seller adjustment", f"adjust:{uuid.uuid4()}")
    sync_product_visibility(listing)
    audit(actor, "stock_updated", listing)


def check_buyable(listing, buyer, quantity):
    if listing.category == Category.COW or listing.seller_id == buyer.pk:
        raise Conflict(_("This listing cannot be added to your cart."))
    if listing.inventory.on_hand - listing.inventory.reserved < quantity:
        raise Conflict(_("The requested quantity is unavailable."))
    if listing.category == Category.DAIRY:
        dairy = listing.approved.dairy
        if quantity < dairy.min_order or (dairy.max_order and quantity > dairy.max_order):
            raise Conflict(_("The quantity is outside this product's order limits."))


@retry_sqlite_contention
@transaction.atomic
def set_cart(buyer, listing_id, quantity):
    User.objects.select_for_update().get(pk=buyer.pk)
    listing = public_listings().filter(pk=listing_id).first()
    if not listing:
        raise Conflict(_("This listing is no longer available."))
    check_buyable(listing, buyer, quantity)
    CartItem.objects.update_or_create(buyer=buyer, listing=listing,
        defaults={"quantity":quantity, "revision":listing.approved})


@retry_sqlite_contention
@transaction.atomic
def place_orders(buyer, data):
    User.objects.select_for_update().get(pk=buyer.pk)
    existing = Checkout.objects.filter(buyer=buyer, key=data["key"]).first()
    if existing:
        return list(existing.orders.all())
    cart_scope = CartItem.objects.filter(buyer=buyer)
    if data.get("listing_id") is not None:
        cart_scope = cart_scope.filter(listing_id=data["listing_id"])
    lines = list(cart_scope.order_by("listing_id"))
    if not lines:
        raise Conflict(_("Your cart is empty."))
    listings = {row.pk: row for row in public_listings().filter(pk__in=[line.listing_id for line in lines])}
    groups = defaultdict(list)
    for line in lines:
        listing = listings.get(line.listing_id)
        if not listing:
            raise Conflict(_("A cart item is no longer available."))
        if line.revision_id != listing.approved_id:
            raise Conflict(_("A listing changed. Refresh its quantity in the cart to confirm the current details."))
        check_buyable(listing, buyer, line.quantity)
        if data["fulfilment"] == Order.Fulfilment.DELIVERY:
            if not listing.approved.delivery:
                raise Conflict(_("One or more products are pickup only."))
            districts = {district.strip().casefold() for district in listing.approved.delivery_districts.split(",")}
            if data.get("state") != listing.approved.state or not data.get("district") or data["district"].casefold() not in districts:
                raise Conflict(_("One or more products cannot be delivered to your district."))
        if data["fulfilment"] == Order.Fulfilment.PICKUP and not listing.approved.pickup_available:
            raise Conflict(_("One or more products require delivery."))
        groups[listing.seller_id].append((line, listing))
    checkout = Checkout.objects.create(buyer=buyer, key=data["key"])
    orders = []
    for seller_id, items in groups.items():
        subtotal = sum(listing.approved.price * line.quantity for line, listing in items)
        fee = max(listing.approved.delivery_fee for _, listing in items) if data["fulfilment"] == "DELIVERY" else Decimal("0")
        order = Order.objects.create(
            checkout=checkout, buyer=buyer, seller_id=seller_id, fulfilment=data["fulfilment"],
            address=data["address"] if data["fulfilment"] == "DELIVERY" else "",
            delivery_district=(data.get("district") or "") if data["fulfilment"] == "DELIVERY" else "",
            delivery_state=(data.get("state") or "") if data["fulfilment"] == "DELIVERY" else "",
            map_point=(data.get("map_point") or {}) if data["fulfilment"] == "DELIVERY" else {},
            subtotal=subtotal, fee=fee, total=subtotal+fee,
            expires_at=timezone.now()+timedelta(hours=SiteSetting.number("order_hours",48)),
        )
        Payment.objects.create(order=order)
        for line, listing in items:
            adjust_stock(listing.inventory, 0, line.quantity, "checkout", f"order:{order.pk}:{listing.pk}:reserve")
            sync_product_visibility(listing)
            OrderItem.objects.create(order=order, listing=listing, revision=listing.approved,
                selling_unit=listing.approved.dairy.selling_unit if listing.category==Category.DAIRY else listing.approved.equipment.get_unit_display(),
                available_until=listing.inventory.available_until if listing.category==Category.DAIRY and listing.approved.dairy.product_code=="MILK" else None,
                collection_date=listing.inventory.collection_date if listing.category==Category.DAIRY else None,
                title=listing.approved.title, unit_price=listing.approved.price, quantity=line.quantity,
                line_total=listing.approved.price*line.quantity,
                map_point=listing.approved.map_point if order.fulfilment == "PICKUP" else {},
                pickup_address=listing.approved.pickup_address if order.fulfilment == "PICKUP" else "")
        audit(buyer, "order_placed", order)
        notice(order.seller, "order_placed", str(order.pk), "order_detail", order.pk)
        orders.append(order)
    CartItem.objects.filter(buyer=buyer, pk__in=[line.pk for line in lines]).delete()
    return orders


ORDER_TERMINAL = {Order.State.COMPLETED, Order.State.CANCELLED, Order.State.REJECTED, Order.State.EXPIRED}
ORDER_RELEASE = {Order.State.CANCELLED, Order.State.REJECTED, Order.State.EXPIRED}


def settle_order(order, target):
    if target in ORDER_RELEASE | {Order.State.COMPLETED}:
        for line in order.lines.select_related("listing__inventory"):
            delta = -line.quantity if target == Order.State.COMPLETED else 0
            adjust_stock(line.listing.inventory, delta, -line.quantity, target.lower(),
                         f"order:{order.pk}:{line.listing_id}:settle")
            sync_product_visibility(line.listing)
    order.state = target
    order.save(update_fields=["state","reason","previous_state","updated_at"])


@retry_sqlite_contention
@transaction.atomic
def order_action(order, actor, action, reason="", data=None):
    order = Order.objects.select_for_update(of=("self",)).select_related("buyer","seller","payment").get(pk=order.pk)
    state = order.state
    buyer = actor and actor.pk == order.buyer_id
    seller = actor and actor.pk == order.seller_id
    target = None
    if seller and action == "confirm" and state == Order.State.PENDING and order.expires_at > timezone.now():
        wrong_batch = order.lines.filter(expired_order_lines()).exists()
        if wrong_batch:
            raise Conflict(_("An item in this order has expired."))
        if order.fulfilment == Order.Fulfilment.PICKUP and order.lines.filter(pickup_address="").exists():
            if len(reason.strip()) < 6:
                raise Conflict(_("Enter private pickup instructions before confirming this order."))
            order.lines.filter(pickup_address="").update(pickup_address=reason[:350])
        target = Order.State.CONFIRMED
    elif seller and action == "reject" and state == Order.State.PENDING:
        target = Order.State.REJECTED
    elif seller and action == "prepare" and state == Order.State.CONFIRMED:
        if order.lines.filter(expired_order_lines()).exists():
            raise Conflict(_("An item in this order has expired."))
        target = Order.State.PREPARING
    elif seller and action == "schedule" and state in {Order.State.CONFIRMED, Order.State.PREPARING, Order.State.READY, Order.State.DISPATCHED}:
        data = data or {}
        at = data.get("at")
        if at and (at <= timezone.now() or order.lines.filter(Q(available_until__lt=at)|Q(revision__dairy__expiry__lt=timezone.localtime(at).date())).exists()):
            raise Conflict(_("Choose a future fulfilment time before the product expires."))
        order.fulfilment_at = at
        order.fulfilment_note = data.get("note", "")[:350]
        order.save(update_fields=["fulfilment_at","fulfilment_note","updated_at"])
        audit(actor, "order_schedule", order)
        notice(order.buyer, "order_update", str(order.pk), "order_detail", order.pk)
        return
    elif seller and action == "fulfil" and state in {Order.State.CONFIRMED, Order.State.PREPARING}:
        if order.lines.filter(expired_order_lines()).exists():
            raise Conflict(_("An item in this order has expired."))
        target = Order.State.READY if order.fulfilment == "PICKUP" else Order.State.DISPATCHED
    elif buyer and action == "complete" and state in {Order.State.READY, Order.State.DISPATCHED}:
        target = Order.State.COMPLETED
    elif action == "cancel" and (buyer or seller) and state in {Order.State.PENDING, Order.State.CONFIRMED, Order.State.PREPARING, Order.State.READY}:
        target = Order.State.CANCELLED
    elif actor is None and action == "expire" and (
        state == Order.State.PENDING and order.expires_at <= timezone.now() or
        state in {Order.State.PENDING, Order.State.CONFIRMED, Order.State.PREPARING, Order.State.READY} and
        order.lines.filter(expired_order_lines()).exists()
    ):
        target = Order.State.EXPIRED
    elif action in {"payment_report","payment_confirm"} and state in {Order.State.READY, Order.State.DISPATCHED, Order.State.COMPLETED}:
        payment = order.payment
        if action == "payment_report" and seller and payment.state == Payment.State.UNPAID:
            payment.state = Payment.State.REPORTED
        elif action == "payment_confirm" and buyer and payment.state == Payment.State.REPORTED:
            payment.state = Payment.State.ACKNOWLEDGED
        else:
            raise Conflict(_("This payment acknowledgement is unavailable."))
        payment.save(update_fields=["state","updated_at"])
        audit(actor, action, order)
        notice(order.buyer if seller else order.seller, "payment_update", str(order.pk), "order_detail", order.pk)
        return
    if not target:
        raise Conflict(_("This action is unavailable for the current order state."))
    if target in {Order.State.CANCELLED, Order.State.REJECTED} and not reason:
        raise Conflict(_("Enter a reason for cancellation or rejection."))
    if target in ORDER_RELEASE and order.payment.state != Payment.State.UNPAID:
        if action == "expire":
            open_case(order.buyer, "Product availability expired after payment was reported; resolve manually.", order=order, kind=Case.Kind.DISPUTE)
            return
        raise Conflict(_("Payment has been reported. Raise a dispute for manual resolution."))
    order.reason = reason[:300]
    settle_order(order, target)
    audit(actor, f"order_{target.lower()}", order)
    recipients = [order.seller if buyer else order.buyer] if actor else [order.buyer, order.seller]
    for recipient in recipients:
        notice(recipient, "order_update", str(order.pk), "order_detail", order.pk)


@retry_sqlite_contention
@transaction.atomic
def create_cow_request(buyer, listing_id, data):
    listing = public_listings().filter(pk=listing_id, category=Category.COW).first()
    if not listing or listing.seller_id == buyer.pk:
        raise Conflict(_("This cow is unavailable or belongs to your account."))
    if CowRequest.objects.filter(buyer=buyer, listing=listing, state__in=["OPEN","COUNTERED","AGREED","RESERVED","PURCHASE","DISPUTED"]).exists():
        raise Conflict(_("You already have an open request for this cow."))
    row = CowRequest.objects.create(
        buyer=buyer, seller=listing.seller, listing=listing, revision=listing.approved,
        amount=data["amount"], purpose=data["purpose"], location=data["location"], message=data["message"],
        map_point=data.get("map_point") or {},
        expires_at=timezone.now()+timedelta(hours=SiteSetting.number("request_hours",96)),
    )
    Offer.objects.create(request=row, author=buyer, amount=row.amount)
    notice(row.seller, "cow_request_created", listing.approved.title, "cow_detail", row.pk)
    audit(buyer, "cow_request_created", row)
    return row


COW_TERMINAL = {CowRequest.State.COMPLETED,CowRequest.State.CANCELLED,CowRequest.State.EXPIRED,CowRequest.State.DECLINED}


COW_NEGOTIATION = {CowRequest.State.OPEN, CowRequest.State.COUNTERED}
COW_INSPECTION = {CowRequest.State.AGREED, CowRequest.State.RESERVED}


def release_cow(row):
    if row.holds_cow and row.listing.state == Listing.State.RESERVED:
        row.listing.state = Listing.State.PUBLISHED if row.listing.expires_at and row.listing.expires_at > timezone.now() else Listing.State.EXPIRED
        row.listing.save(update_fields=["state","updated_at"])
    row.holds_cow = False
    row.reservation_until = None
    row.reservation_requested_until = None


def reserve_cow(row):
    if row.holds_cow:
        if row.listing.state != Listing.State.RESERVED:
            raise Conflict(_("The listing is no longer available for purchase."))
        return
    if not public_listings().filter(pk=row.listing_id, approved_id=row.revision_id).exists():
        raise Conflict(_("The cow is reserved by another buyer, changed, or no longer published."))
    if not Listing.objects.filter(pk=row.listing_id, state=Listing.State.PUBLISHED, approved_id=row.revision_id, current_id=row.revision_id).update(state=Listing.State.RESERVED, updated_at=timezone.now()):
        raise Conflict(_("Another buyer has reserved this cow."))
    row.listing.state = Listing.State.RESERVED
    row.holds_cow = True


@retry_sqlite_contention
@transaction.atomic
def cow_action(row, actor, action, data):
    locked_listing = Listing.objects.select_for_update().get(pk=row.listing_id)
    row = CowRequest.objects.select_for_update(of=("self",)).select_related("buyer","seller","revision").get(pk=row.pk)
    row.listing = locked_listing
    now = timezone.now()
    state = row.state
    buyer = actor is not None and actor.pk == row.buyer_id
    seller = actor is not None and actor.pk == row.seller_id
    participant = buyer or seller
    expired = row.expires_at and row.expires_at <= now
    if state == CowRequest.State.RESERVED and row.reservation_until and row.reservation_until <= now:
        release_cow(row)
        row.state = state = CowRequest.State.AGREED
        row.save()
        audit(None, "cow_reservation_expired", row)
        for user in (row.buyer, row.seller):
            notice(user, "cow_request_update", row.revision.title, "cow_detail", row.pk)
        if actor is None and action == "expire":
            return
    if action == "counter" and participant and state in COW_NEGOTIATION and not expired and ((seller and state == CowRequest.State.OPEN) or (buyer and state == CowRequest.State.COUNTERED)):
        row.amount = data["amount"]
        row.state = CowRequest.State.COUNTERED if seller else CowRequest.State.OPEN
        Offer.objects.create(request=row, author=actor, amount=row.amount)
    elif action == "accept" and not expired and ((seller and state == CowRequest.State.OPEN) or (buyer and state == CowRequest.State.COUNTERED)):
        if not public_listings(include_reserved=True).filter(pk=row.listing_id, approved_id=row.revision_id).exists():
            raise Conflict(_("The listing changed or is no longer available."))
        row.state = CowRequest.State.AGREED
        row.expires_at = None
    elif action == "request_reservation" and buyer and state == CowRequest.State.AGREED:
        until = data["until"]
        if not now < until <= now + timedelta(days=30):
            raise Conflict(_("Choose a reservation deadline within the next 30 days."))
        if not public_listings().filter(pk=row.listing_id,approved_id=row.revision_id).exists():
            raise Conflict(_("This cow is not available for reservation."))
        row.reservation_requested_until = until
    elif action == "decline_reservation" and participant and state == CowRequest.State.AGREED and row.reservation_requested_until:
        row.reservation_requested_until = None
    elif action == "reserve" and seller and state == CowRequest.State.AGREED:
        until = data["until"]
        if not now < until <= now + timedelta(days=30):
            raise Conflict(_("Choose a reservation deadline within the next 30 days."))
        reserve_cow(row)
        row.state = CowRequest.State.RESERVED
        row.reservation_until = until
        row.reservation_requested_until = None
    elif action == "release" and participant and state == CowRequest.State.RESERVED:
        release_cow(row)
        row.state = CowRequest.State.AGREED
        row.buyer_agreed = row.seller_agreed = False
    elif action == "inspect" and participant and state in COW_INSPECTION:
        if not now < data["at"] <= now + timedelta(days=90):
            raise Conflict(_("Choose an inspection date within the next 90 days."))
        if (row.listing.state not in {Listing.State.PUBLISHED, Listing.State.RESERVED} or row.listing.approved_id != row.revision_id or (row.listing.state == Listing.State.RESERVED and not row.holds_cow)):
            raise Conflict(_("This listing changed or is no longer available."))
        row.inspection_at, row.inspection_place = data["at"], data["place"]
        row.inspection_map_point = data.get("inspection_map_point") or {}
        row.inspection_proposer = actor
        row.inspection_accepted = False
        row.buyer_inspected = row.seller_inspected = row.buyer_agreed = row.seller_agreed = False
    elif action == "inspection_accept" and participant and state in COW_INSPECTION and row.inspection_at and row.inspection_at > now and row.inspection_proposer_id and row.inspection_proposer_id != actor.pk and not row.inspection_accepted:
        row.inspection_accepted = True
    elif action == "inspection_decline" and participant and state in COW_INSPECTION and row.inspection_at and not (row.buyer_inspected or row.seller_inspected):
        row.inspection_at = None
        row.inspection_place = ""
        row.inspection_map_point = {}
        row.inspection_proposer = None
        row.inspection_accepted = False
    elif action == "inspected" and participant and state in COW_INSPECTION and row.inspection_accepted and row.inspection_at and row.inspection_at <= now:
        setattr(row, "buyer_inspected" if buyer else "seller_inspected", True)
    elif action == "purchase" and participant and state in COW_INSPECTION and row.buyer_inspected and row.seller_inspected:
        if (row.listing.state not in {Listing.State.PUBLISHED, Listing.State.RESERVED} or row.listing.approved_id != row.revision_id or (row.listing.state == Listing.State.RESERVED and not row.holds_cow)):
            raise Conflict(_("This listing is no longer available."))
        setattr(row, "buyer_agreed" if buyer else "seller_agreed", True)
        if row.buyer_agreed and row.seller_agreed:
            reserve_cow(row)
            row.state = CowRequest.State.PURCHASE
            row.reservation_until = None
            row.reservation_requested_until = None
            row.expires_at = None
    elif action == "transport" and participant and state == CowRequest.State.PURCHASE and not row.payment_reported and not (row.buyer_confirmed or row.seller_confirmed):
        method = data["method"]
        if method == Order.Fulfilment.DELIVERY and not row.revision.delivery:
            raise Conflict(_("Seller-arranged transport is not offered for this listing."))
        if method == Order.Fulfilment.PICKUP and not row.revision.pickup_available:
            raise Conflict(_("Buyer pickup is not offered for this listing."))
        if not now < data["at"] <= now + timedelta(days=90):
            raise Conflict(_("Choose a future handover date within 90 days."))
        row.transport_method, row.transport_at, row.transport_place = method, data["at"], data["place"]
        row.transport_map_point = data.get("map_point") or {}
        row.transport_fee = data["fee"] if method == Order.Fulfilment.DELIVERY else Decimal("0")
        row.transport_proposer = actor
        row.transport_accepted = False
    elif action == "transport_accept" and participant and state == CowRequest.State.PURCHASE and not row.transport_accepted and row.transport_proposer_id and row.transport_proposer_id != actor.pk and row.transport_at and row.transport_at > now:
        row.transport_accepted = True
    elif action == "payment_report" and seller and state == CowRequest.State.PURCHASE and row.transport_accepted and not row.payment_reported:
        row.payment_reported = True
    elif action == "payment_confirm" and buyer and state == CowRequest.State.PURCHASE and row.payment_reported and not row.payment_acknowledged:
        row.payment_acknowledged = True
    elif action == "handover" and participant and state == CowRequest.State.PURCHASE:
        if not (row.holds_cow and row.transport_accepted and row.transport_at and row.transport_at <= now and row.payment_acknowledged and row.listing.state == Listing.State.RESERVED):
            raise Conflict(_("Confirm payment and complete the agreed pickup or delivery before handover."))
        setattr(row, "buyer_confirmed" if buyer else "seller_confirmed", True)
        if row.buyer_confirmed and row.seller_confirmed:
            row.state = CowRequest.State.COMPLETED
            row.holds_cow = False
            Listing.objects.filter(pk=row.listing_id).update(state=Listing.State.SOLD, updated_at=now)
            adjust_stock(row.listing.inventory, -1, 0, "cow handover", f"cow:{row.pk}:sold")
            for other in CowRequest.objects.filter(listing=row.listing, state__in=COW_NEGOTIATION | COW_INSPECTION).exclude(pk=row.pk):
                other.state = CowRequest.State.CANCELLED
                other.reason = "Cow sold to another buyer."
                other.save(update_fields=["state","reason","updated_at"])
                notice(other.buyer,"cow_request_update", row.revision.title,"cow_detail",other.pk)
    elif action in {"cancel","decline"} and participant and state in COW_NEGOTIATION | COW_INSPECTION | {CowRequest.State.PURCHASE}:
        if action == "decline" and not seller:
            raise Conflict(_("Only the seller can decline a request."))
        if row.payment_reported or row.buyer_confirmed or row.seller_confirmed:
            raise Conflict(_("Payment or handover has been reported. Raise a dispute instead of cancelling."))
        if not data.get("reason"):
            raise Conflict(_("Enter a reason for cancellation or rejection."))
        row.reason = data["reason"][:300]
        row.state = CowRequest.State.CANCELLED if action == "cancel" else CowRequest.State.DECLINED
        release_cow(row)
    elif actor is None and action == "expire" and expired and state in COW_NEGOTIATION:
        row.state = CowRequest.State.EXPIRED
    else:
        raise Conflict(_("This action is unavailable for the current request state. Refresh the transaction and check the next step."))
    row.save()
    audit(actor, f"cow_{action}", row)
    recipients = [row.seller if buyer else row.buyer] if actor else [row.buyer,row.seller]
    for user in recipients:
        notice(user, "cow_request_update", row.revision.title, "cow_detail", row.pk)


def release_due_reservations(listing_id=None, limit=30):
    """Release a bounded number of elapsed optional holds. Scheduled maintenance handles the full queue."""
    rows = CowRequest.objects.filter(state=CowRequest.State.RESERVED,reservation_until__lte=timezone.now()).order_by("reservation_until")
    if listing_id is not None:
        rows = rows.filter(listing_id=listing_id)
    for row in list(rows[:limit]):
        try:
            cow_action(row,None,"expire",{})
        except Conflict:
            continue


@transaction.atomic
def open_case(actor, reason, *, listing=None, order=None, cow=None, kind=Case.Kind.SUPPORT):
    if order:
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.state in ORDER_TERMINAL or order.state == Order.State.DISPUTED:
            raise Conflict(_("Only an active transaction can be disputed."))
        order.previous_state = order.state
        order.state = Order.State.DISPUTED
        order.save(update_fields=["previous_state","state","updated_at"])
    if cow:
        Listing.objects.select_for_update().get(pk=cow.listing_id)
        cow = CowRequest.objects.select_for_update().get(pk=cow.pk)
        if cow.state in COW_TERMINAL or cow.state == CowRequest.State.DISPUTED:
            raise Conflict(_("Only an active transaction can be disputed."))
        cow.previous_state = cow.state
        cow.state = CowRequest.State.DISPUTED
        cow.save(update_fields=["previous_state","state","updated_at"])
    case = Case.objects.create(filed_by=actor, reason=reason, listing=listing, order=order, cow_request=cow, kind=kind)
    audit(actor, "case_opened", case)
    for admin in User.objects.filter(role=User.Role.ADMIN):
        notice(admin, "case_opened", str(case.pk), "case_detail", case.pk)
    return case


@transaction.atomic
def resolve_case(case, admin, resolution, action):
    case = Case.objects.select_related("order","cow_request__listing").get(pk=case.pk)
    if case.state not in {Case.State.OPEN,Case.State.REVIEW}:
        raise Conflict(_("This case is already closed."))
    if action == "review":
        case.state = Case.State.REVIEW
    else:
        case.state = Case.State.DISMISSED if action == "dismiss" else Case.State.RESOLVED
        if case.order_id and case.order.state == Order.State.DISPUTED:
            order = case.order
            target = Order.State.CANCELLED if action == "cancel" else order.previous_state
            settle_order(order, target)
            notice(order.seller if case.filed_by_id == order.buyer_id else order.buyer, "order_update", str(order.pk), "order_detail", order.pk)
        if case.cow_request_id and case.cow_request.state == CowRequest.State.DISPUTED:
            cow = case.cow_request
            if action == "cancel":
                release_cow(cow)
                cow.state = CowRequest.State.CANCELLED
            else:
                cow.state = cow.previous_state
                if cow.state == CowRequest.State.RESERVED and cow.reservation_until and cow.reservation_until <= timezone.now():
                    release_cow(cow)
                    cow.state = CowRequest.State.AGREED
                elif cow.expires_at and cow.expires_at <= timezone.now():
                    release_cow(cow)
                    cow.state = CowRequest.State.EXPIRED
            cow.save()
            notice(cow.seller if case.filed_by_id == cow.buyer_id else cow.buyer, "cow_request_update",
                   cow.revision.title, "cow_detail", cow.pk)
    case.resolution = resolution
    case.save(update_fields=["state","resolution","updated_at"])
    audit(admin, "case_updated", case, action)
    notice(case.filed_by, "case_update", str(case.pk), "case_detail", case.pk)


def hold_for_account_change(actor, user):
    for order in Order.objects.filter(Q(buyer=user)|Q(seller=user)).exclude(state__in=ORDER_TERMINAL|{Order.State.DISPUTED}):
        open_case(actor, "Account access changed. Administrative resolution required.", order=order, kind=Case.Kind.DISPUTE)
    for row in CowRequest.objects.filter(Q(buyer=user)|Q(seller=user)).exclude(state__in=COW_TERMINAL|{CowRequest.State.DISPUTED}):
        open_case(actor, "Account access changed. Administrative resolution required.", cow=row, kind=Case.Kind.DISPUTE)
    audit(actor, "account_access_changed", user)
