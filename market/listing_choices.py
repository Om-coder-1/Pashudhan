from django.utils.translation import gettext_lazy as _

UNKNOWN = "UNKNOWN"
AGES = [("UNDER1", _("Below 1 year")), ("1TO2", _("1 to below 2 years")), ("2TO4", _("2 to below 4 years")), ("4TO6", _("4 to below 6 years")), ("6TO8", _("6 to below 8 years")), ("8PLUS", _("8 years or above")), (UNKNOWN, _("Don't know"))]
AGE_BOUNDS = {"UNDER1": (0, 12), "1TO2": (12, 24), "2TO4": (24, 48), "4TO6": (48, 72), "6TO8": (72, 96), "8PLUS": (96, 301)}
HEALTH = [("NONE", _("No known health problem")), ("TREATMENT", _("Currently under treatment")), ("PROBLEM", _("Has a known health problem")), (UNKNOWN, _("Don't know"))]
HEALTH_PROBLEMS = [("MOBILITY", _("Difficulty walking")), ("FEEDING", _("Feeding difficulty")), ("UDDER", _("Udder or milk concern")), ("INJURY", _("Injury")), ("OTHER", _("Other"))]
PRODUCTS = [("MILK", _("Fresh cow milk")), ("CURD", _("Curd")), ("PANEER", _("Paneer")), ("GHEE", _("Ghee")), ("BUTTER", _("Butter")), ("BUTTERMILK", _("Buttermilk")), ("CHEESE", _("Cheese")), ("OTHER", _("Other dairy product"))]
EQUIPMENT = [("TRACTOR", _("Tractor")), ("ROTAVATOR", _("Rotavator")), ("CULTIVATOR", _("Cultivator")), ("PLOUGH", _("Plough")), ("SPRAYER", _("Sprayer")), ("PUMP", _("Water pump")), ("MILKING", _("Milking machine")), ("CHAFF", _("Chaff cutter")), ("HARVESTER", _("Harvester")), ("DRILL", _("Seed drill")), ("IRRIGATION", _("Irrigation equipment")), ("TOOLS", _("Hand tools")), ("OTHER", _("Other equipment"))]
WORKING = [("WORKING", _("Working properly")), ("REPAIR", _("Needs repair")), ("NOT_WORKING", _("Not working")), (UNKNOWN, _("Don't know"))]
DAMAGE = [("NONE", _("No known damage")), ("DAMAGE", _("Has damage")), (UNKNOWN, _("Don't know"))]
PROBLEMS = [("DAMAGED", _("Damaged part")), ("MISSING", _("Missing part")), ("MECHANICAL", _("Mechanical problem")), ("ELECTRICAL", _("Electrical problem")), ("BODY", _("Body damage")), ("OTHER", _("Other problem"))]
STORAGE = [("CHILLED", _("Keep refrigerated")), ("FROZEN", _("Keep frozen")), ("COOL", _("Cool dry place")), ("OTHER", _("Other"))]
TREATMENTS = [("RAW", _("Raw")), ("PASTEURISED", _("Pasteurised")), ("OTHER", _("Other")), (UNKNOWN, _("Don't know"))]
SESSIONS = [("MORNING", _("Morning")), ("EVENING", _("Evening")), ("BOTH", _("Morning and evening"))]
REASONS = [("HERD", _("Reducing herd size")), ("FINANCE", _("Financial requirement")), ("CHANGE", _("Changing farming activity")), ("MOVING", _("Moving to another location")), ("OTHER", _("Other")), ("PRIVATE", _("Prefer not to say"))]
CORRECTIONS = [("PHOTO", _("Photograph needs correction")), ("CATEGORY", _("Incorrect product category")), ("PRICE", _("Price needs correction")), ("DETAILS", _("Product information is inconsistent")), ("LOCATION", _("Location needs correction")), ("CONDITION", _("Known condition needs clarification")), ("AVAILABILITY", _("Product availability needs correction")), ("OTHER", _("Other reason"))]
PHOTO_LIMITS = {"COW": 6, "DAIRY": 3, "EQUIPMENT": 5}
REQUIRED_ANGLES = {"FRONT", "LEFT", "RIGHT", "REAR"}
LABELS = {
    "health_status": _("Seller-declared health"), "health_problem": _("Known health problem"),
    "health_note": _("Short health note"), "age_range": _("Approximate age"),
    "feeding_types": _("Feeding type"), "sale_reason": _("Reason for sale"),
    "product_code": _("Product type"), "storage_code": _("Storage"),
    "storage_note": _("Storage instructions"), "collection_date": _("Collection date"),
    "availability_session": _("Availability"), "treatment": _("Milk treatment"),
    "equipment_code": _("Equipment type"), "working_status": _("Working status"),
    "damage_status": _("Known damage"), "problem": _("Known problem"),
    "problem_note": _("Short problem description"), "horsepower": _("Horsepower (HP)"),
    "usage_hours": _("Usage hours"), "invoice_available": _("Invoice available"),
    "warranty_available": _("Warranty available"),
}
