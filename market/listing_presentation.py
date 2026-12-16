from django.utils.translation import gettext as _
from .listing_choices import LABELS

PUBLIC = {
    "COW": ("animal", "breed", "age_label", "lactation", "milk_yield", "health_status", "health_problem", "health_note", "color", "weight", "pregnancy", "pregnancy_months", "vaccinated", "lactation_number", "feeding_types", "sale_reason", "negotiable"),
    "DAIRY": ("product_code", "product_type", "selling_unit", "packaged", "producer", "collection_date", "availability_session", "treatment", "manufactured", "expiry", "storage_code", "storage_note", "ingredients", "min_order"),
    "EQUIPMENT": ("equipment_code", "equipment_type", "condition", "working_status", "damage_status", "problem", "problem_note", "brand", "model_name", "year", "horsepower", "usage_hours", "capacity", "power", "compatibility", "invoice_available", "warranty_available", "negotiable"),
}
LEGACY = {"COW": ("breed", "animal", "age_label", "lactation", "milk_yield", "color", "health", "reason", "vaccinated"), "DAIRY": ("product_type", "selling_unit", "expiry", "storage", "ingredients"), "EQUIPMENT": ("equipment_type", "condition", "brand", "model_name", "defects")}


def fields(revision, private=False):
    category = revision.listing.category
    detail = getattr(revision, {"COW":"cow", "DAIRY":"dairy", "EQUIPMENT":"equipment"}[category])
    names = (PUBLIC if revision.structured else LEGACY)[category]
    if private:
        names += {"COW": ("tag", "vet_exam"), "DAIRY": ("licence", "licence_required"), "EQUIPMENT": ("serial",)}[category]
    result = []
    for name in names:
        value = getattr(detail, name)
        if name=="breed" and value=="UNKNOWN":
            value=_("Don't know")
        if value == "" or value == []:
            continue
        if value is None:
            if name not in ("vaccinated", "milk_yield", "invoice_available", "warranty_available"):
                continue
            value = _("Don't know")
        elif isinstance(value, bool):
            value = _("Yes") if value else _("No")
        elif hasattr(detail, "get_" + name + "_display"):
            value = getattr(detail, "get_" + name + "_display")()
        elif isinstance(value, list):
            value = ", ".join(str(_(item)) for item in value)
        label = {"age_label": _("Approximate age"), "selling_unit": _("One selling unit")}.get(name)
        if label is None:
            label = LABELS.get(name, detail._meta.get_field(name).verbose_name)
        result.append((label, value))
    return result
