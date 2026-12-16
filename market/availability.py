"""Marketplace availability is not a statement of food safety or shelf life."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

INDIA = ZoneInfo("Asia/Kolkata")


def milk_deadline(collection_date):
    from .models import SiteSetting
    now = timezone.now()
    if collection_date != now.astimezone(INDIA).date():
        raise ValueError(_("Confirm today's milk availability."))
    end = datetime.combine(collection_date + timedelta(days=1), time.min, INDIA)
    return min(end, now + timedelta(hours=min(24, SiteSetting.number("fresh_milk_hours", 12))))


def eligible_dairy_q():
    return (Q(approved__dairy__product_code="MILK", inventory__available_until__gt=timezone.now()) &
            (Q(approved__dairy__expiry__isnull=True) | Q(approved__dairy__expiry__gte=timezone.localdate()))) | (
        ~Q(approved__dairy__product_code="MILK") & Q(approved__dairy__expiry__gte=timezone.localdate()))


def expired_order_lines():
    return Q(revision__dairy__expiry__lt=timezone.localdate()) | Q(available_until__lte=timezone.now())
