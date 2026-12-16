"""Canonical state and union territory names shared by forms and geocoding."""
from django.utils.translation import gettext_lazy as _, override

REGIONS = {
    "AN": _("Andaman and Nicobar Islands"), "AP": _("Andhra Pradesh"),
    "AR": _("Arunachal Pradesh"), "AS": _("Assam"), "BR": _("Bihar"),
    "CH": _("Chandigarh"), "CG": _("Chhattisgarh"),
    "DH": _("Dadra and Nagar Haveli and Daman and Diu"), "DL": _("Delhi"),
    "GA": _("Goa"), "GJ": _("Gujarat"), "HR": _("Haryana"),
    "HP": _("Himachal Pradesh"), "JK": _("Jammu and Kashmir"),
    "JH": _("Jharkhand"), "KA": _("Karnataka"), "KL": _("Kerala"),
    "LA": _("Ladakh"), "LD": _("Lakshadweep"), "MP": _("Madhya Pradesh"),
    "MH": _("Maharashtra"), "MN": _("Manipur"), "ML": _("Meghalaya"),
    "MZ": _("Mizoram"), "NL": _("Nagaland"), "OD": _("Odisha"),
    "PY": _("Puducherry"), "PB": _("Punjab"), "RJ": _("Rajasthan"),
    "SK": _("Sikkim"), "TN": _("Tamil Nadu"), "TS": _("Telangana"),
    "TR": _("Tripura"), "UP": _("Uttar Pradesh"),
    "UK": _("Uttarakhand"), "WB": _("West Bengal"),
}

# The displayed English names are stable database values, including the old Maharashtra default.
with override("en"):
    STATE_NAMES = {code: str(label) for code, label in REGIONS.items()}
STATE_CHOICES = [(STATE_NAMES[code], label) for code, label in REGIONS.items()]
STATE_OPTIONS = [("", _("Select a state or union territory")), *STATE_CHOICES]
INDIA_BOUNDS = ((6, 67), (38, 98))

LEGACY_CODES = {"CT":"CG","DN":"DH","DD":"DH","OR":"OD","TG":"TS","UT":"UK"}
ALIASES = {
    "nct of delhi":"DL", "national capital territory of delhi":"DL", "new delhi":"DL",
    "jammu & kashmir":"JK", "andaman & nicobar islands":"AN", "pondicherry":"PY",
    "orissa":"OD", "दिल्ली":"DL", "महाराष्ट्र":"MH",
    "dadra and nagar haveli":"DH", "daman and diu":"DH",
}


def state_name(address):
    code = str(address.get("ISO3166-2-lvl4") or "").upper()
    if code.startswith("IN-"):
        code = code[3:]
        if result := STATE_NAMES.get(LEGACY_CODES.get(code,code)):
            return result
    candidate = str(address.get("state") or address.get("region") or address.get("state_district") or "").strip()
    key = candidate.casefold()
    return STATE_NAMES.get(ALIASES.get(key)) or next((name for name in STATE_NAMES.values() if name.casefold()==key), "")
