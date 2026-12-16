"""Location form validation and the reverse-geocoding endpoint."""
import json
import re
import unicodedata
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.models import MapLookup, RateBucket
from accounts.security import rate_limit
from config.india import INDIA_BOUNDS, state_name


def coordinates(latitude, longitude):
    if latitude in (None, "") and longitude in (None, ""):
        return {}
    if not re.fullmatch(r"-?\d{1,3}(?:\.\d{1,6})?", str(latitude)) or not re.fullmatch(
        r"-?\d{1,3}(?:\.\d{1,6})?", str(longitude)
    ):
        raise ValidationError(_("Select a valid location on the map."))
    lat, lon = Decimal(latitude), Decimal(longitude)
    (south, west), (north, east) = INDIA_BOUNDS
    if not (south <= lat <= north and west <= lon <= east):
        raise ValidationError(_("Choose a location in India."))
    return {"lat": str(lat), "lon": str(lon)}


class MapFormMixin:
    map_targets = {}
    map_point_field = "map_point"

    def __init__(self, *args, map_initial=None, **kwargs):
        super().__init__(*args, **kwargs)
        point = map_initial
        if point is None and getattr(self, "instance", None):
            point = getattr(self.instance, self.map_point_field, None)
        point = point or {}
        self.fields["map_latitude"] = forms.CharField(widget=forms.HiddenInput, required=False, max_length=12)
        self.fields["map_longitude"] = forms.CharField(widget=forms.HiddenInput, required=False, max_length=12)
        self.initial.update(map_latitude=point.get("lat", ""), map_longitude=point.get("lon", ""))
        self.map_bindings = json.dumps({
            source: self.add_prefix(target) for source, target in self.map_targets.items()
        })

    def clean(self):
        data = super().clean()
        data[self.map_point_field] = coordinates(data.get("map_latitude"), data.get("map_longitude"))
        return data


def district_name(value):
    value = str(value or "").strip()
    return re.sub(r"\s+(district|zilla|subdistrict|taluka)$", "", value, flags=re.IGNORECASE).strip()


def clean_address(payload, exact):
    if not isinstance(payload, dict):
        return None
    address = payload.get("address")
    if not isinstance(address, dict) or address.get("country_code", "").lower() != "in":
        return None
    state = state_name(address)
    if not state:
        return None
    district = district_name(address.get("state_district") or address.get("district") or address.get("county"))
    locality = next((address.get(field) for field in (
        "city", "town", "village", "municipality", "hamlet", "suburb"
    ) if address.get(field)), "")
    taluka = district_name(address.get("county") or address.get("municipality"))
    if district_name(taluka).casefold() in {district.casefold(), str(locality).casefold()}:
        taluka = ""
    postal = str(address.get("postcode") or "")
    road = address.get("road") or address.get("pedestrian") or ""
    street = " ".join(filter(None, [address.get("house_number"), road])) if exact else ""
    district = district or str(locality) or state
    location = ", ".join(dict.fromkeys(filter(None, [locality, district, state])))
    line = ", ".join(dict.fromkeys(filter(None, [street, locality, taluka, district, state, postal])))
    return {
        "state": state, "district": district[:60], "locality": str(locality)[:90],
        "taluka": str(taluka)[:80], "pin": postal if re.fullmatch(r"[1-9]\d{5}", postal) else "",
        "street": street[:160], "address": line[:350], "area": location[:100],
        "exact": exact,
    }


def reserve_provider_slot(key):
    now = timezone.now()
    with transaction.atomic():
        bucket, _created = RateBucket.objects.select_for_update().get_or_create(
            pk=key, defaults={"expires_at": now},
        )
        if bucket.expires_at > now:
            return False
        bucket.expires_at = now + timedelta(milliseconds=1100)
        bucket.save(update_fields=["expires_at"])
        return True


def request_map_data(url, params, *, cached):
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment or parts.username:
        raise ValueError("Invalid geocoder URL")
    query = urlencode(params)
    identity = sha256(f"map-provider:{parts.netloc.lower()}".encode()).hexdigest()
    key = sha256(f"{url}:{query}".encode()).hexdigest()
    now = timezone.now()
    if cached:
        entry = MapLookup.objects.filter(pk=key, expires_at__gt=now).first()
        if entry:
            return entry.result
    if not reserve_provider_slot(identity):
        raise BlockingIOError
    remote = Request(f"{url}?{query}", headers={
        "User-Agent": settings.MAP_GEOCODER_USER_AGENT, "Accept": "application/json",
    })
    with urlopen(remote, timeout=5) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("Geocoder response exceeded limit")
    payload = json.loads(raw)
    if cached:
        MapLookup.objects.update_or_create(pk=key, defaults={"result":payload,"expires_at":now+timedelta(days=7)})
    return payload


def reverse_provider(point, exact):
    url = settings.MAP_GEOCODER_URL
    exact = exact and urlsplit(url).hostname != "nominatim.openstreetmap.org"
    precision = 6 if exact else 2
    params = {
        "lat":format(round(Decimal(point["lat"]),precision),"f"),
        "lon":format(round(Decimal(point["lon"]),precision),"f"),
        "format":"jsonv2","addressdetails":1,"zoom":18 if exact else 14,"accept-language":"en",
    }
    return clean_address(request_map_data(url,params,cached=not exact), exact) or {}


def search_provider(place):
    params = {"q":place,"format":"jsonv2","countrycodes":"in","addressdetails":1,
              "limit":5,"layer":"address","accept-language":"en"}
    rows = request_map_data(settings.MAP_SEARCH_URL,params,cached=True)
    if not isinstance(rows,list):
        return []
    results = []
    for row in rows[:5]:
        address = clean_address(row,False)
        if not address:
            continue
        try:
            point = coordinates(
                format(round(Decimal(row["lat"]),6),"f"),format(round(Decimal(row["lon"]),6),"f"),
            )
        except (KeyError, InvalidOperation, ValidationError, TypeError):
            continue
        results.append({"point":point,"location":address,
                        "label":", ".join(dict.fromkeys(filter(None,[str(row.get("name") or "")[:90],address["area"],address["pin"]])))})
    return results


@require_POST
@rate_limit("search-map",20,60)
def search_location(request):
    search = " ".join(request.POST.get("place","").split())
    # Explicit place or PIN searches only. No keystroke lookups or street/house-number queries.
    if not 3 <= len(search) <= 90 or (not re.fullmatch(r"[1-9]\d{5}",search) and
        any(not (char.isalpha() or char in " ,.-'") and
            not unicodedata.category(char).startswith("M") for char in search)):
        return JsonResponse({"error":"invalid"},status=400)
    if not settings.MAP_SEARCH_URL:
        return JsonResponse({"error":"unavailable"},status=503)
    try:
        return JsonResponse({"results":search_provider(search)})
    except BlockingIOError:
        return JsonResponse({"error":"busy"},status=429)
    except (URLError,OSError,ValueError):
        return JsonResponse({"error":"unavailable"},status=503)


@require_POST
@rate_limit("reverse-map", 30, 60)
def reverse_location(request):
    try:
        point = coordinates(request.POST.get("latitude"), request.POST.get("longitude"))
    except (ValidationError, InvalidOperation):
        return JsonResponse({"error":"invalid"},status=400)
    if not point:
        return JsonResponse({"error":"invalid"},status=400)
    if not settings.MAP_GEOCODER_URL:
        return JsonResponse({"error":"unavailable"},status=503)
    try:
        result = reverse_provider(point, settings.MAP_GEOCODER_EXACT)
    except BlockingIOError:
        return JsonResponse({"error":"busy"},status=429)
    except (URLError, OSError, ValueError):
        return JsonResponse({"error":"unavailable"},status=503)
    return JsonResponse({"location":result} if result else {"error":"no_address"})
