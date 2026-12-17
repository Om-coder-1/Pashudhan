from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import AccountToken, MapLookup, RateBucket
from market.models import CowRequest, Listing, Order, ListingDraft
from market.availability import expired_order_lines
from market.services import Conflict, audit, cow_action, notice, order_action


class Command(BaseCommand):
    help = "Expire overdue cow requests, orders, listings and dairy batches without double releases."

    def handle(self, *args, **options):
        now = timezone.now()
        cow_count = order_count = listing_count = 0
        for row in CowRequest.objects.filter(Q(expires_at__lte=now,state__in=["OPEN","COUNTERED"])|Q(reservation_until__lte=now,state="RESERVED")).iterator():
            try:
                cow_action(row,None,"expire",{})
                cow_count += 1
            except Conflict:
                continue
        orders = Order.objects.filter(
            Q(state="PENDING",expires_at__lte=now)
            | (Q(state__in=["PENDING","CONFIRMED","PREPARING","READY"]) & (Q(lines__revision__dairy__expiry__lt=timezone.localdate()) | Q(lines__available_until__lte=now)))
        ).distinct()
        for order in orders.iterator():
            try:
                order_action(order,None,"expire")
                order_count += 1
            except Conflict:
                continue
        Listing.objects.filter(category="DAIRY", approved__dairy__product_code="MILK", state="PUBLISHED", inventory__available_until__lte=now).update(state="OUT_OF_STOCK")
        scope = Listing.objects.filter(state__in=["PUBLISHED","OUT_OF_STOCK"]).filter(
            Q(expires_at__lte=now)|Q(category="DAIRY",approved__dairy__expiry__lt=timezone.localdate())
        )
        for pk in scope.values_list("pk",flat=True).iterator():
            with transaction.atomic():
                if scope.filter(pk=pk).update(state="EXPIRED",updated_at=now):
                    row=Listing.objects.select_related("seller","approved").get(pk=pk)
                    audit(None,"listing_expired",row)
                    notice(row.seller,"listing_expired",row.approved.title,"listing_preview",pk)
                    listing_count += 1
        from market.drafts import cleanup_unused_uploads
        cleanup_unused_uploads()
        MapLookup.objects.filter(expires_at__lt=now).delete()
        RateBucket.objects.filter(expires_at__lte=now).delete()
        AccountToken.objects.filter(expires_at__lte=now).delete()
        self.stdout.write(f"Cow requests expired: {cow_count}. Orders expired: {order_count}. Listings expired: {listing_count}.")
