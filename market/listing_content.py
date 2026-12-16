"""Local deterministic content; never infer missing seller declarations."""
from django.utils.translation import gettext as _, override
from .listing_choices import PRODUCTS, EQUIPMENT


def generate(revision, detail, category):
    with override(revision.content_language):
        if category == "COW":
            animal = detail.get_animal_display()
            title = " ".join([str(_(detail.breed)) if detail.breed != "UNKNOWN" else "", str(animal)]).strip()
            parts = []
            if detail.age_months is not None or detail.age_range not in ("", "UNKNOWN"):
                parts.append(_("Approximate age: %(age)s.") % {"age": detail.age_label})
            parts.append(_("Milk status: %(status)s.") % {"status": detail.get_lactation_display()})
            if detail.lactation == "LACTATING" and detail.milk_yield is not None:
                parts.append(_("Around %(yield)s litres of milk per day.") % {"yield": detail.milk_yield})
            parts.append(_("Seller-declared health: %(health)s.") % {"health": detail.get_health_status_display()})
            if detail.health_problem:
                parts.append(str(detail.get_health_problem_display()) + ": " + detail.health_note)
        elif category == "DAIRY":
            title = str(dict(PRODUCTS).get(detail.product_code, detail.product_type))
            if detail.product_code == "OTHER":
                title = detail.product_type
            title += " - " + detail.selling_unit
            parts = []
            if detail.product_code == "MILK":
                parts.append(_("Seller-declared milk treatment: %(treatment)s.") % {"treatment": detail.get_treatment_display()})
                parts.append(_("Availability: %(availability)s.") % {"availability": detail.get_availability_session_display()})
            elif detail.storage_code:
                parts.append(_("Storage: %(storage)s.") % {"storage": detail.get_storage_code_display()})
        else:
            name = detail.equipment_type if detail.equipment_code == "OTHER" else dict(EQUIPMENT).get(detail.equipment_code, detail.equipment_type)
            title = " ".join(str(x) for x in (detail.get_condition_display(), detail.brand, name) if x)
            parts = [_("Working status: %(status)s.") % {"status": detail.get_working_status_display()}, _("Seller-declared damage: %(damage)s.") % {"damage": detail.get_damage_status_display()}]
            if detail.problem:
                parts.append(str(detail.get_problem_display()) + ": " + detail.problem_note)
        location = ", ".join(filter(None, (revision.locality, revision.district)))
        description = [_("%(product)s available in %(location)s.") % {"product": title, "location": location}, *parts]
        if getattr(detail, "negotiable", False):
            description.append(_("Price is negotiable."))
        return title[:120], " ".join(description)
