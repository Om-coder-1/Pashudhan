import uuid
from . import listing_choices as choices
from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from config.india import STATE_CHOICES

USER = settings.AUTH_USER_MODEL


class Category(models.TextChoices):
    COW = "COW", _("Cows")
    DAIRY = "DAIRY", _("Dairy products")
    EQUIPMENT = "EQUIPMENT", _("Farm equipment")


class Timestamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Listing(Timestamped):
    class State(models.TextChoices):
        DRAFT = "DRAFT", _("Draft")
        SUBMITTED = "SUBMITTED", _("Pending")
        IN_REVIEW = "IN_REVIEW", _("In review")
        CHANGES = "CHANGES", _("Changes requested")
        REJECTED = "REJECTED", _("Rejected")
        PUBLISHED = "PUBLISHED", _("Approved")
        RESERVED = "RESERVED", _("Reserved")
        SOLD = "SOLD", _("Sold")
        OUT_OF_STOCK = "OUT_OF_STOCK", _("Out of stock")
        EXPIRED = "EXPIRED", _("Expired")
        WITHDRAWN = "WITHDRAWN", _("Withdrawn")
        ARCHIVED = "ARCHIVED", _("Archived")
        SUSPENDED = "SUSPENDED", _("Suspended")

    seller = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="listings")
    category = models.CharField(max_length=10, choices=Category)
    state = models.CharField(max_length=16, choices=State, default=State.DRAFT, db_index=True)
    current = models.ForeignKey("Revision", null=True, on_delete=models.PROTECT, related_name="+")
    approved = models.ForeignKey("Revision", null=True, on_delete=models.PROTECT, related_name="+")
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    demo = models.BooleanField(default=False)
    legacy_source_id = models.PositiveIntegerField(null=True, blank=True, unique=True)
    moderation_reason = models.TextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=["category", "state", "-created_at"])]

    @property
    def total_available(self):
        if self.category != Category.DAIRY or not self.approved_id or self.approved.dairy.net_quantity is None:
            return ""
        detail=self.approved.dairy
        amount=detail.net_quantity*self.inventory.available_units
        unit=detail.unit
        if unit=="mL" and amount>=1000:
            amount/=1000
            unit="L"
        elif unit=="g" and amount>=1000:
            amount/=1000
            unit="kg"
        label={"L":_("litre"),"mL":_("ml"),"kg":_("kg"),"g":_("g"),"pack":_("pack")}.get(unit,unit)
        return f"{amount.normalize():f} {label}"

    def __str__(self):
        return self.current.title if self.current_id else f"Listing {self.pk}"


class Revision(Timestamped):
    @property
    def selling_unit(self):
        if self.listing.category == Category.DAIRY:
            return self.dairy.selling_unit
        if self.listing.category == Category.EQUIPMENT:
            return self.equipment.get_unit_display()
        return ""

    structured = models.BooleanField(default=False)
    seller_note = models.CharField(max_length=150, blank=True)
    generated_content = models.BooleanField(default=False)

    map_point = models.JSONField(default=dict, blank=True)
    geocoded_address = models.CharField(_("Map lookup address (private)"), max_length=450, blank=True)
    gps_accuracy = models.DecimalField(_("GPS accuracy (metres)"), max_digits=8, decimal_places=2, null=True, blank=True)
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="revisions")
    version = models.PositiveIntegerField()
    author = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(_("Listing title"), max_length=125)
    description = models.TextField(_("Description"), max_length=3000)
    content_language = models.CharField(_("Description language"), max_length=2, default="en",
                                        choices=[("en","English"), ("mr", "मराठी"), ("hi", "हिन्दी")])
    price = models.DecimalField(_("Price (INR)"), max_digits=11, decimal_places=2, db_index=True)
    district = models.CharField(_("District"), max_length=100, db_index=True)
    locality = models.CharField(_("Town or locality"), max_length=100)
    state = models.CharField(_("State or union territory"), max_length=55, choices=STATE_CHOICES, default="Maharashtra", db_index=True)
    pickup_address = models.CharField(_("Private pickup address"), max_length=350, blank=True)
    pickup_landmark = models.CharField(_("Pickup landmark"), max_length=150, blank=True)
    map_taluka = models.CharField(_("Taluka"), max_length=80, blank=True)
    map_pin = models.CharField(_("PIN code"), max_length=6, blank=True)
    availability = models.CharField(_("Availability and pickup details"), max_length=180)
    delivery = models.BooleanField(_("Local delivery available"), default=False)
    service_area = models.CharField(_("Delivery areas and lead time"), max_length=200, blank=True)
    delivery_districts = models.CharField(_("Delivery districts separated by commas"), max_length=200, blank=True)
    pickup_available = models.BooleanField(_("Pickup available"), default=True)
    delivery_fee = models.DecimalField(_("Delivery fee (INR)"), max_digits=8, decimal_places=2, default=0)
    consent = models.BooleanField(_("I confirm ownership, accuracy and permission to publish the photos"), default=False)
    seller_consent = models.CharField(max_length=250, blank=True)
    proposed_quantity = models.PositiveIntegerField(null=True)
    frozen_at = models.DateTimeField(null=True)

    @property
    def approximate_point(self):
        from decimal import Decimal
        if not self.map_point:
            return {}
        return {axis: format(round(Decimal(self.map_point[axis]),1),"f") for axis in ("lat","lon")}

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["listing", "version"], name="unique_listing_revision"),
            models.CheckConstraint(condition=Q(price__gt=0, delivery_fee__gte=0), name="valid_listing_amounts"),
        ]


class StructuredDetail(models.Model):
    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        if self.revision_id and self.revision.structured:
            from django.core.exceptions import ValidationError
            from .listing_rules import detail_errors
            errors=detail_errors(self.revision.listing.category,{field.name:getattr(self,field.name) for field in self._meta.fields})
            if errors:
                raise ValidationError(errors)


class CowDetails(StructuredDetail):
    age_range = models.CharField(max_length=12, blank=True, choices=choices.AGES)
    health_status = models.CharField(max_length=12, blank=True, choices=choices.HEALTH)
    health_problem = models.CharField(max_length=12, blank=True, choices=choices.HEALTH_PROBLEMS)
    health_note = models.CharField(max_length=150, blank=True)
    feeding_types = models.JSONField(default=list, blank=True)
    sale_reason = models.CharField(max_length=12, blank=True, choices=choices.REASONS)

    @property
    def age_label(self):
        if self.age_months is not None:
            return _("%(months)s months") % {"months": self.age_months}
        return self.get_age_range_display() if self.age_range else _("Don't know")

    class Purpose(models.TextChoices):
        DAIRY = "DAIRY", _("Dairy")
        BREEDING = "BREEDING", _("Breeding")
        HUSBANDRY = "HUSBANDRY", _("Husbandry")

    revision = models.OneToOneField(Revision, on_delete=models.PROTECT, related_name="cow")
    breed = models.CharField(_("Breed"), max_length=60, db_index=True,
        choices=[(v, _("Don't know") if v == "UNKNOWN" else _(v)) for v in (
            "Gir", "Sahiwal", "Red Sindhi", "Tharparkar", "Rathi", "Kankrej", "Hariana", "Ongole",
            "Deoni", "Khillari", "Jersey Cross", "HF Cross", "Holstein Friesian", "Jersey",
            "Indigenous", "Crossbreed", "Other", "UNKNOWN",
        )])
    animal = models.CharField(_("Female cow or heifer"), max_length=6, choices=[("COW", _("Adult cow")), ("HEIFER", _("Heifer"))])
    display_name = models.CharField(_("Cow name or reference"), max_length=80, blank=True)
    origin = models.CharField(_("Origin"), max_length=100, blank=True)
    weight = models.DecimalField(_("Approximate weight in kg"), max_digits=6, decimal_places=2, null=True, blank=True)
    birth_date = models.DateField(_("Date of birth"), null=True, blank=True)
    age_months = models.PositiveSmallIntegerField(_("Age in months"), null=True, blank=True)
    color = models.CharField(_("Colour and identifying marks"), max_length=100, blank=True)
    tag = models.CharField(_("Private ear tag or ID"), max_length=80, blank=True, db_index=True)
    lactation = models.CharField(_("Lactation status"), max_length=9,
        choices=[("LACTATING", _("Lactating")), ("DRY", _("Dry")), ("HEIFER", _("Has not calved yet")), ("UNKNOWN", _("Don't know"))])
    milk_yield = models.DecimalField(_("Daily milk yield (litres)"), max_digits=5, decimal_places=2, null=True, blank=True)
    milk_pattern = models.CharField(_("Morning, evening and historical milk yields"), max_length=250, blank=True)
    lactation_stage = models.CharField(_("Lactation stage"), max_length=80, blank=True)
    yield_date = models.DateField(_("Yield observation date"), null=True, blank=True)
    milking_frequency = models.PositiveSmallIntegerField(_("Milkings per day"), null=True, blank=True)
    lactation_number = models.PositiveSmallIntegerField(_("Lactation number"), null=True, blank=True)
    calved_at = models.DateField(_("Last calving date"), null=True, blank=True)
    pregnancy = models.CharField(_("Pregnancy status"), max_length=7,
        choices=[("YES", _("Yes")), ("NO", _("No")), ("UNKNOWN", _("Unknown"))], blank=True, default="UNKNOWN")
    expected_calving = models.DateField(_("Expected calving date"), null=True, blank=True)
    calves = models.PositiveSmallIntegerField(_("Previous calves"), null=True, blank=True)
    pregnancy_months = models.PositiveSmallIntegerField(_("Months pregnant"), null=True, blank=True)
    reproduction = models.CharField(_("Breeding and calving history"), max_length=500, blank=True)
    health = models.TextField(_("Health, recent illness and special care"), max_length=1000, blank=True)
    vaccinated = models.BooleanField(_("Vaccinated (seller declaration)"), null=True, blank=True)
    vaccination = models.CharField(_("Vaccination status or date"), max_length=150, blank=True)
    deworming = models.CharField(_("Deworming status or date"), max_length=150)
    vet_exam = models.DateField(_("Last veterinary examination"), null=True, blank=True)
    feeding = models.CharField(_("Feeding, fodder and supplements"), max_length=500, blank=True)
    housing = models.CharField(_("Housing, maintenance and temperament"), max_length=300, blank=True)
    taluka = models.CharField(_("Taluka"), max_length=80, blank=True)
    pin = models.CharField(_("Pickup PIN code"), max_length=6, blank=True)
    purpose = models.CharField(_("Lawful sale purpose"), max_length=9, choices=Purpose)
    reason = models.CharField(_("Reason for sale"), max_length=350, blank=True)
    negotiable = models.BooleanField(_("Price is negotiable"), default=False)
    inspection = models.CharField(_("Inspection availability"), max_length=200)
    transport = models.CharField(_("Pickup or transport arrangements"), max_length=200)
    welfare = models.BooleanField(_("I acknowledge lawful sale and animal welfare requirements"), default=False)


class DairyDetails(StructuredDetail):
    product_code = models.CharField(max_length=12, blank=True, choices=choices.PRODUCTS)
    collection_date = models.DateField(null=True, blank=True)
    availability_session = models.CharField(max_length=12, blank=True, choices=choices.SESSIONS)
    treatment = models.CharField(max_length=12, blank=True, choices=choices.TREATMENTS)
    storage_code = models.CharField(max_length=12, blank=True, choices=choices.STORAGE)
    storage_note = models.CharField(max_length=150, blank=True)

    @property
    def selling_unit(self):
        amount = self.net_quantity
        label={"L":_("litre"),"mL":_("ml"),"g":_("g"),"kg":_("kg"),"pack":_("pack")}.get(self.unit,self.get_unit_display())
        return f"{amount.normalize():f} {label}" if amount else label

    revision = models.OneToOneField(Revision, on_delete=models.PROTECT, related_name="dairy")
    product_type = models.CharField(_("Product type"), max_length=70)
    producer = models.CharField(_("Brand or producer"), max_length=120)
    milk_source = models.CharField(_("Cow milk source"), max_length=200)
    ingredients = models.CharField(_("Ingredients and allergens"), max_length=400)
    packaged = models.BooleanField(_("Packaged product"), default=False)
    unit = models.CharField(_("Unit"), max_length=6, choices=[(v, v) for v in ["L", "mL", "kg", "g", "pack"]])
    negotiable = models.BooleanField(_("Price is negotiable"), default=False)
    packaging = models.CharField(_("Packaging information"), max_length=140, blank=True)
    net_quantity = models.DecimalField(_("Net quantity"), max_digits=7, decimal_places=2, null=True, blank=True)
    min_order = models.PositiveIntegerField(_("Minimum order units"), default=1)
    max_order = models.PositiveIntegerField(_("Maximum order units"), null=True, blank=True)
    batch = models.CharField(_("Batch or lot number"), max_length=80)
    manufactured = models.DateField(_("Packed or manufactured on"), null=True, blank=True)
    expiry = models.DateField(_("Use-by or best-before date"), db_index=True, null=True, blank=True)
    storage = models.CharField(_("Storage and temperature"), max_length=200)
    licence = models.CharField(_("Private FSSAI number or applicability explanation"), max_length=180)
    licence_required = models.BooleanField(_("FSSAI documentation applies"), default=None, null=True, blank=True)
    cold_chain = models.CharField(_("Cold chain or pickup conditions"), max_length=180)
    returns = models.CharField(_("Return or refund terms"), max_length=200)


class EquipmentDetails(StructuredDetail):
    equipment_code = models.CharField(max_length=12, blank=True, choices=choices.EQUIPMENT)
    working_status = models.CharField(max_length=12, blank=True, choices=choices.WORKING)
    damage_status = models.CharField(max_length=12, blank=True, choices=choices.DAMAGE)
    problem = models.CharField(max_length=12, blank=True, choices=choices.PROBLEMS)
    problem_note = models.CharField(max_length=150, blank=True)
    horsepower = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    usage_hours = models.PositiveIntegerField(null=True, blank=True)
    invoice_available = models.BooleanField(null=True, blank=True)
    warranty_available = models.BooleanField(null=True, blank=True)

    revision = models.OneToOneField(Revision, on_delete=models.PROTECT, related_name="equipment")
    equipment_type = models.CharField(_("Equipment type"), max_length=80)
    brand = models.CharField(_("Brand"), max_length=80)
    model_name = models.CharField(_("Model"), max_length=80)
    condition = models.CharField(_("Condition"), max_length=12,
        choices=[("NEW", _("New")), ("USED", _("Used")), ("REFURBISHED", _("Refurbished"))])
    year = models.PositiveSmallIntegerField(_("Manufacture year"), null=True, blank=True)
    unit = models.CharField(_("Sale unit"), max_length=6, default="piece",
                            choices=[("piece", _("Piece")), ("set", _("Set")), ("kit", _("Kit"))])
    capacity = models.CharField(_("Capacity"), max_length=100, blank=True)
    power = models.CharField(_("Power supply and voltage"), max_length=120, blank=True)
    dimensions = models.CharField(_("Dimensions and weight"), max_length=120, blank=True)
    material = models.CharField(_("Material"), max_length=120, blank=True)
    compatibility = models.CharField(_("Compatibility and accessories"), max_length=200)
    serial = models.CharField(_("Private serial number"), max_length=80, blank=True)
    warranty = models.CharField(_("Warranty and invoice availability"), max_length=200)
    defects = models.CharField(_("Known defects or none"), max_length=200)
    service = models.CharField(_("Installation and service terms"), max_length=200)
    usage = models.CharField(_("Usage and maintenance history"), max_length=280, blank=True)
    negotiable = models.BooleanField(_("Price is negotiable"), default=False)


class ListingImage(models.Model):
    @property
    def url(self):
        from django.urls import reverse
        return reverse("listing_image", args=[self.pk])

    angle = models.CharField(max_length=12, blank=True, choices=[
        ("FRONT", _("Front View")), ("LEFT", _("Left Side View")),
        ("RIGHT", _("Right Side View")), ("REAR", _("Rear View")),
        ("EXTRA", _("Additional photograph")),
    ])
    content_hash = models.CharField(max_length=64, blank=True)

    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, related_name="images")
    file = models.ImageField(upload_to="images/")
    uploader = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [models.UniqueConstraint(fields=["revision", "angle"], condition=Q(angle__in=["FRONT", "LEFT", "RIGHT", "REAR"]), name="unique_revision_photo_angle")]


class Evidence(models.Model):
    class Kind(models.TextChoices):
        OWNERSHIP = "OWNERSHIP", _("Ownership evidence")
        VET = "VET", _("Veterinary evidence")
        MEDICAL = "MEDICAL", _("Medical or supporting record photo")
        LICENCE = "LICENCE", _("Food licence evidence")
        OTHER = "OTHER", _("Supplementary evidence")

    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, related_name="documents")
    file = models.FileField(upload_to="private/listings/")
    kind = models.CharField(max_length=10, choices=Kind)
    uploader = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")


class Review(Timestamped):
    class Decision(models.TextChoices):
        CHANGES = "CHANGES", _("Request changes")
        REJECTED = "REJECTED", _("Reject")
        APPROVED = "APPROVED", _("Approve")

    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, related_name="reviews")
    assignee = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="review_tasks")
    decision = models.CharField(max_length=9, choices=Decision, blank=True)
    notes = models.TextField(blank=True)
    correction_reasons = models.JSONField(default=list, blank=True)
    photo_checks = models.JSONField(default=list, blank=True)
    replacement_angles = models.JSONField(default=list, blank=True)
    checklist = models.BooleanField(default=False)
    internal_notes = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    seller_response = models.TextField(blank=True)
    appealed = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["decision", "assignee"])]
        constraints = [models.UniqueConstraint(fields=["revision"], condition=Q(decision=""), name="one_open_review")]


class Inventory(Timestamped):
    @property
    def available_units(self):
        return max(0,self.on_hand-self.reserved)

    available_until = models.DateTimeField(null=True, blank=True)
    collection_date = models.DateField(null=True, blank=True)
    availability_confirmed_at = models.DateTimeField(null=True, blank=True)

    listing = models.OneToOneField(Listing, on_delete=models.PROTECT, related_name="inventory")
    on_hand = models.PositiveIntegerField(default=1)
    reserved = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(on_hand__gte=F("reserved")), name="reserve_within_inventory")]


class StockMovement(models.Model):
    inventory = models.ForeignKey(Inventory, on_delete=models.PROTECT, related_name="movements")
    on_hand_delta = models.IntegerField(default=0)
    reserved_delta = models.IntegerField(default=0)
    reason = models.CharField(max_length=40)
    reference = models.CharField(max_length=120, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Favorite(Timestamped):
    buyer = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="favorites")
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["buyer", "listing"], name="unique_favorite")]


class CartItem(Timestamped):
    buyer = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="cart_lines")
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT)
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["buyer", "listing"], name="unique_cart_line"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="positive_cart_quantity"),
        ]


class Checkout(Timestamped):
    buyer = models.ForeignKey(USER, on_delete=models.PROTECT)
    key = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["buyer", "key"], name="checkout_per_buyer_key")]


class Order(Timestamped):
    map_point = models.JSONField(default=dict, blank=True)
    fulfilment_at = models.DateTimeField(null=True, blank=True)
    fulfilment_note = models.CharField(max_length=350, blank=True)
    class State(models.TextChoices):
        PREPARING = "PREPARING", _("Preparing order")
        PENDING = "PENDING", _("Pending acceptance")
        CONFIRMED = "CONFIRMED", _("Confirmed")
        READY = "READY", _("Ready for pickup")
        DISPATCHED = "DISPATCHED", _("Dispatched")
        COMPLETED = "COMPLETED", _("Completed")
        CANCELLED = "CANCELLED", _("Cancelled")
        REJECTED = "REJECTED", _("Rejected")
        EXPIRED = "EXPIRED", _("Expired")
        DISPUTED = "DISPUTED", _("Disputed")

    class Fulfilment(models.TextChoices):
        PICKUP = "PICKUP", _("Pickup")
        DELIVERY = "DELIVERY", _("Local delivery")

    checkout = models.ForeignKey(Checkout, on_delete=models.PROTECT, related_name="orders")
    buyer = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="purchases")
    seller = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="sales")
    state = models.CharField(max_length=12, choices=State, default=State.PENDING, db_index=True)
    fulfilment = models.CharField(max_length=8, choices=Fulfilment)
    address = models.CharField(max_length=400, blank=True)
    delivery_district = models.CharField(max_length=60, blank=True)
    delivery_state = models.CharField(max_length=55, choices=STATE_CHOICES, blank=True)
    subtotal = models.DecimalField(max_digits=16, decimal_places=2)
    fee = models.DecimalField(max_digits=14, decimal_places=2)
    total = models.DecimalField(max_digits=16, decimal_places=2)
    expires_at = models.DateTimeField(db_index=True)
    reason = models.CharField(max_length=300, blank=True)
    previous_state = models.CharField(max_length=12, blank=True)

    class Meta:
        indexes = [models.Index(fields=["buyer", "state"]), models.Index(fields=["seller", "state"])]
        constraints = [
            models.CheckConstraint(condition=~Q(buyer=F("seller")), name="order_distinct_participants"),
            models.UniqueConstraint(fields=["checkout", "seller"], name="one_order_per_checkout_seller"),
        ]


class OrderItem(models.Model):
    selling_unit = models.CharField(max_length=50, blank=True)
    available_until = models.DateTimeField(null=True, blank=True)
    collection_date = models.DateField(null=True, blank=True)

    map_point = models.JSONField(default=dict, blank=True)
    pickup_address = models.CharField(max_length=350, blank=True)
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="lines")
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT)
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    title = models.CharField(max_length=125)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=11, decimal_places=2)
    line_total = models.DecimalField(max_digits=16, decimal_places=2)


class Payment(Timestamped):
    class State(models.TextChoices):
        UNPAID = "UNPAID", _("Unpaid")
        REPORTED = "REPORTED", _("Reported by seller")
        ACKNOWLEDGED = "ACKNOWLEDGED", _("Acknowledged by buyer")

    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="payment")
    state = models.CharField(max_length=12, choices=State, default=State.UNPAID)


class CowRequest(Timestamped):
    map_point = models.JSONField(default=dict, blank=True)
    inspection_map_point = models.JSONField(default=dict, blank=True)
    class State(models.TextChoices):
        OPEN = "OPEN", _("Awaiting seller")
        COUNTERED = "COUNTERED", _("Counteroffer")
        AGREED = "AGREED", _("Price agreed")
        RESERVED = "RESERVED", _("Temporarily reserved")
        PURCHASE = "PURCHASE", _("Purchase confirmed")
        COMPLETED = "COMPLETED", _("Completed")
        DECLINED = "DECLINED", _("Declined")
        CANCELLED = "CANCELLED", _("Cancelled")
        EXPIRED = "EXPIRED", _("Expired")
        DISPUTED = "DISPUTED", _("Disputed")

    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="cow_requests")
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    buyer = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="cow_buys")
    seller = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="cow_sales")
    state = models.CharField(max_length=12, choices=State, default=State.OPEN, db_index=True)
    amount = models.DecimalField(max_digits=11, decimal_places=2)
    purpose = models.CharField(max_length=9, choices=CowDetails.Purpose)
    location = models.CharField(max_length=100)
    message = models.TextField(max_length=1000)
    reservation_until = models.DateTimeField(null=True, blank=True, db_index=True)
    reservation_requested_until = models.DateTimeField(null=True, blank=True)
    transport_map_point = models.JSONField(default=dict, blank=True)
    inspection_proposer = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    inspection_accepted = models.BooleanField(default=False)
    buyer_inspected = models.BooleanField(default=False)
    seller_inspected = models.BooleanField(default=False)
    buyer_agreed = models.BooleanField(default=False)
    seller_agreed = models.BooleanField(default=False)
    transport_method = models.CharField(max_length=8, choices=Order.Fulfilment, blank=True)
    transport_at = models.DateTimeField(null=True, blank=True)
    transport_place = models.CharField(max_length=350, blank=True)
    transport_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    transport_proposer = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    transport_accepted = models.BooleanField(default=False)
    payment_reported = models.BooleanField(default=False)
    payment_acknowledged = models.BooleanField(default=False)

    @property
    def total(self):
        return self.amount + self.transport_fee

    inspection_at = models.DateTimeField(null=True, blank=True)
    inspection_place = models.CharField(max_length=250, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    buyer_confirmed = models.BooleanField(default=False)
    seller_confirmed = models.BooleanField(default=False)
    reason = models.CharField(max_length=300, blank=True)
    previous_state = models.CharField(max_length=12, blank=True)
    holds_cow = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["listing", "state"])]
        constraints = [
            models.CheckConstraint(condition=~Q(buyer=F("seller")), name="cow_distinct_participants"),
            models.UniqueConstraint(fields=["listing"], condition=Q(holds_cow=True), name="one_reservation_per_cow"),
            models.UniqueConstraint(fields=["buyer", "listing"], condition=Q(state__in=["OPEN","COUNTERED","AGREED","RESERVED","PURCHASE","DISPUTED"]), name="one_open_request_per_buyer_cow"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="positive_cow_offer"),
        ]


class Offer(models.Model):
    request = models.ForeignKey(CowRequest, on_delete=models.PROTECT, related_name="offers")
    author = models.ForeignKey(USER, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=11, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)


class Conversation(Timestamped):
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT)
    buyer = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    seller = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["listing", "buyer", "seller"], name="unique_listing_thread"),
            models.CheckConstraint(condition=~Q(buyer=F("seller")), name="thread_distinct_participants"),
        ]


class Message(models.Model):
    thread = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="messages")
    sender = models.ForeignKey(USER, on_delete=models.PROTECT)
    body = models.TextField(max_length=3000)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)


class Notice(models.Model):
    recipient = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="notices")
    event = models.CharField(max_length=60)
    label = models.CharField(max_length=180, blank=True)
    link = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["recipient", "read_at", "-created_at"])]


class Case(Timestamped):
    class Kind(models.TextChoices):
        REPORT = "REPORT", _("Listing report")
        DISPUTE = "DISPUTE", _("Transaction dispute")
        SUPPORT = "SUPPORT", _("Support request")

    class State(models.TextChoices):
        OPEN = "OPEN", _("Open")
        REVIEW = "REVIEW", _("Under review")
        RESOLVED = "RESOLVED", _("Resolved")
        DISMISSED = "DISMISSED", _("Dismissed")

    filed_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="cases")
    reported_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=8, choices=Kind)
    listing = models.ForeignKey(Listing, null=True, blank=True, on_delete=models.PROTECT)
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.PROTECT)
    cow_request = models.ForeignKey(CowRequest, null=True, blank=True, on_delete=models.PROTECT)
    state = models.CharField(max_length=10, choices=State, default=State.OPEN, db_index=True)
    reason = models.TextField(max_length=1500)
    resolution = models.TextField(blank=True)


class AuditEvent(models.Model):
    actor = models.ForeignKey(USER, null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=60)
    entity = models.CharField(max_length=45)
    entity_id = models.PositiveBigIntegerField()
    note = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class SiteSetting(models.Model):
    key = models.CharField(max_length=40, primary_key=True)
    value = models.PositiveSmallIntegerField()

    @classmethod
    def number(cls, key, default):
        return cls.objects.filter(pk=key).values_list("value", flat=True).first() or default


class MasterData(models.Model):
    group = models.CharField(max_length=24)
    label = models.CharField(max_length=100)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["group", "label"], name="unique_master_label")]


def public_listings(include_reserved=False):
    from .availability import eligible_dairy_q
    now = timezone.now()
    email = {"seller__email_verified":True} if settings.REQUIRE_EMAIL_VERIFICATION else {}
    return Listing.objects.filter(
        state__in=[Listing.State.PUBLISHED, Listing.State.RESERVED] if include_reserved else [Listing.State.PUBLISHED], demo=False, seller__is_active=True, seller__role="USER",
        approved__isnull=False, current_id=F("approved_id"), expires_at__gt=now,
        inventory__on_hand__gt=F("inventory__reserved"), **email,
    ).exclude(seller__seller__state__in=["REJECTED", "SUSPENDED"]).filter(~Q(category=Category.DAIRY) | eligible_dairy_q()).select_related(
        "approved", "seller", "inventory", "approved__cow", "approved__dairy", "approved__equipment"
    ).prefetch_related("approved__images")


class Rating(Timestamped):
    author = models.ForeignKey(USER, on_delete=models.PROTECT)
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="ratings")
    order_item = models.OneToOneField(OrderItem, null=True, blank=True, on_delete=models.PROTECT)
    cow_request = models.OneToOneField(CowRequest, null=True, blank=True, on_delete=models.PROTECT)
    stars = models.PositiveSmallIntegerField()
    body = models.TextField(max_length=1500)
    published = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(stars__range=(1,5)), name="rating_one_to_five"),
            models.CheckConstraint(condition=(Q(order_item__isnull=False, cow_request__isnull=True)
                | Q(order_item__isnull=True, cow_request__isnull=False)), name="one_rating_source"),
        ]


class ListingDraft(Timestamped):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="listing_drafts")
    seller = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="assisted_drafts", null=True)
    category = models.CharField(max_length=10, choices=Category)
    listing = models.ForeignKey(Listing, null=True, blank=True, on_delete=models.PROTECT)
    source = models.ForeignKey(Revision, null=True, blank=True, on_delete=models.PROTECT)
    submitted = models.ForeignKey(Listing, null=True, blank=True, on_delete=models.PROTECT, related_name="submitted_drafts")
    data = models.JSONField(default=dict, blank=True)
    step = models.PositiveSmallIntegerField(default=1)
    language = models.CharField(max_length=2, default="en")
    deleted = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner","category"],condition=Q(source__isnull=True,submitted__isnull=True,deleted=False),name="one_new_category_draft"),
            models.UniqueConstraint(fields=["owner","source"],condition=Q(source__isnull=False,submitted__isnull=True,deleted=False),name="one_source_working_draft"),
        ]


class DraftPhoto(models.Model):
    @property
    def url(self):
        from django.urls import reverse
        return reverse("draft_image", args=[self.pk])

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    draft = models.ForeignKey(ListingDraft, on_delete=models.CASCADE, related_name="images")
    file = models.ImageField(upload_to="drafts/")
    uploader = models.ForeignKey(USER, on_delete=models.PROTECT)
    angle = models.CharField(max_length=12, blank=True)
    slot = models.CharField(max_length=12, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    content_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["position", "pk"]
