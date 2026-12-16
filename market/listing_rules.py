"""Submission rules shared by forms, stored revisions and reviewer approval."""
from decimal import Decimal
from django.utils import timezone
from django.utils.translation import gettext as _
from . import listing_choices as C


def detail_errors(category, data):
    errors = {}
    def require(*names):
        for name in names:
            if data.get(name) in (None, "", []):
                errors[name] = _("Please select an answer. Choose Don't know if you are unsure.")
    if category == "COW":
        require("animal", "breed", "lactation", "health_status")
        if not data.get("age_range") and data.get("age_months") is None:
            require("age_range")
        if data.get("animal") == "HEIFER" and data.get("lactation") not in ("HEIFER", "UNKNOWN"):
            errors["lactation"] = _("A heifer has not calved yet. Please correct the animal type or milk status.")
        if data.get("health_status") in ("PROBLEM", "TREATMENT"):
            require("health_problem")
            if data.get("health_problem") == "OTHER":
                require("health_note")
        age = data.get("age_months")
        if age is not None and data.get("age_range") in C.AGE_BOUNDS:
            low, high = C.AGE_BOUNDS[data["age_range"]]
            if not low <= age < high:
                errors["age_months"] = _("Exact age must match the selected age range.")
    elif category == "DAIRY":
        require("product_code", "unit", "net_quantity")
        allowed_units={"MILK":{"L"},"CURD":{"g","kg","pack"},"PANEER":{"g","kg","pack"},"BUTTER":{"g","kg","pack"},"CHEESE":{"g","kg","pack"},"BUTTERMILK":{"mL","L","pack"},"GHEE":{"mL","L","g","kg","pack"},"OTHER":{"mL","L","g","kg","pack"}}
        if data.get("product_code") in allowed_units and data.get("unit") not in allowed_units[data["product_code"]]:
            errors["unit"] = _("Choose a suitable measurement unit for this product.")
        if data.get("product_code") == "OTHER":
            require("product_type")
        if data.get("product_code") == "MILK":
            require("collection_date", "availability_session", "treatment")
            if data.get("unit") != "L" or data.get("net_quantity") != Decimal("1"):
                errors["unit"] = _("Fresh milk is sold per litre. Enter the number of litres available.")
            if data.get("collection_date") != timezone.localdate():
                errors["collection_date"] = _("Confirm today's collection date. Refresh availability when the next milk is available.")
        else:
            require("manufactured", "expiry", "storage_code")
            if data.get("storage_code") == "OTHER":
                require("storage_note")
        if data.get("packaged"):
            require("producer", "manufactured", "expiry", "ingredients")
        expiry, made = data.get("expiry"), data.get("manufactured")
        if expiry and expiry < timezone.localdate():
            errors["expiry"] = _("Enter a use-by date of today or later.")
        if made and (made > timezone.localdate() or expiry and made > expiry):
            errors["manufactured"] = _("Check the preparation or packing date.")
        if data.get("net_quantity") is not None and data["net_quantity"] <= 0:
            errors["net_quantity"] = _("Enter a positive amount in one selling unit.")
    else:
        require("equipment_code", "condition", "working_status", "damage_status")
        if data.get("equipment_code") == "OTHER":
            require("equipment_type")
        if data.get("working_status") in ("REPAIR", "NOT_WORKING") or data.get("damage_status") == "DAMAGE":
            require("problem")
            if data.get("problem") == "OTHER":
                require("problem_note")
    for field in ("health_note","problem_note"):
        if (data.get("health_problem")=="OTHER" and field=="health_note" or data.get("problem")=="OTHER" and field=="problem_note") and len(data.get(field,"").strip())<3:
            errors[field]=_("Briefly explain the known problem in at least three characters.")
    return errors


def normalize_detail(category, data):
    if category == "COW":
        if data.get("lactation") != "LACTATING":
            data["milk_yield"] = None
        if data.get("pregnancy") != "YES":
            data["pregnancy_months"] = None
        if data.get("health_status") not in ("PROBLEM", "TREATMENT"):
            data.update(health_problem="", health_note="")
    elif category == "DAIRY":
        if data.get("product_code") != "OTHER":
            data["product_type"]=""
        if not data.get("packaged"):
            data.update(producer="",ingredients="")
        if data.get("product_code") == "MILK" and not data.get("packaged"):
            data["manufactured"]=None
        if data.get("product_code") != "MILK":
            data.update(collection_date=None,availability_session="",treatment="")
    elif category == "EQUIPMENT":
        if data.get("equipment_code") != "OTHER":
            data["equipment_type"]=""
        if data.get("working_status") not in ("REPAIR", "NOT_WORKING") and data.get("damage_status") != "DAMAGE":
            data.update(problem="", problem_note="")
        if data.get("equipment_code") not in ("TRACTOR", "PUMP", "MILKING", "HARVESTER", "CHAFF"):
            data.update(horsepower=None, power="", capacity="", usage_hours=None)
    return data
