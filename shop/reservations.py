"""Release unconfirmed holds exactly once. Never expire dispatched goods."""
from datetime import timedelta
from django.db import transaction
from django.utils.timezone import now, localdate
from .models import Deal, Event, Listing


def release(order, listing):
    if not order.reserved:
        return
    if not listing.data.get('date') or listing.data['date']==order.data.get('batch'):
        listing.stock+=order.quantity
    order.reserved=False
    if listing.state=='Reserved':
        listing.state='Active'


@transaction.atomic
def expire_orders():
    cutoff=now()-timedelta(hours=24)
    count=0
    for order in Deal.objects.select_for_update().filter(state='Ordered',reserved=True):
        listing=Listing.objects.select_for_update().get(pk=order.item_id)
        day=str(localdate())
        expired=listing.data.get('expiry',day)<day or listing.data.get('date',day)!=day
        if order.created>cutoff and not expired:
            continue
        release(order,listing)
        listing.save(update_fields=['stock','state'])
        order.state='Cancelled'
        order.data['reason']='Batch expired' if expired else 'Seller did not confirm within 24 hours'
        order.save()
        for person in [listing.owner,order.owner]:
            Event.objects.create(kind='Notice',owner=person,recipient=person,item=listing,
                                 text=f"Order #{order.pk} cancelled • {order.data['reason']}")
        count+=1
    return count
