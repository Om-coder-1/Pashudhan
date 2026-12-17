from decimal import Decimal
from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from config.india import STATE_OPTIONS
from config.locations import MapFormMixin
from .models import Revision, CowDetails, DairyDetails, EquipmentDetails
from . import listing_choices as C
from .listing_rules import detail_errors, normalize_detail


class ChoiceCards(forms.RadioSelect):
    option_template_name = "market/choice_option.html"


def cards(label, choices, required=True):
    compact = len(choices) <= 6 and required
    return forms.ChoiceField(label=label, choices=list(choices) if compact else [("", _("Choose an answer")), *choices], required=required, widget=ChoiceCards if compact else forms.Select)


class ListingForm(MapFormMixin, forms.ModelForm):
    map_targets = {"state":"state", "district":"district", "locality":"locality", "pin":"map_pin", "street":"pickup_address", "address":"geocoded_address"}
    state = forms.ChoiceField(label=_("State"), choices=STATE_OPTIONS)
    map_pin = forms.RegexField(r"\A[1-9][0-9]{5}\Z", label=_("PIN code (optional)"), required=False, widget=forms.TextInput(attrs={"inputmode":"numeric"}))
    quantity = forms.IntegerField(label=_("Available selling units"), min_value=1, max_value=100000, initial=1)
    fulfilment = cards(_("Pickup or delivery?"), [("PICKUP", _("Pickup")), ("DELIVERY", _("Delivery")), ("BOTH", _("Pickup and delivery"))])
    consent = forms.BooleanField(label=_("I confirm ownership and that these details and photos are accurate."))
    regenerate = forms.BooleanField(label=_("Replace my previous custom title and description with an automatic description"), required=False)

    class Meta:
        model = Revision
        fields = ("price", "state", "district", "locality", "map_pin", "pickup_address", "pickup_landmark", "seller_note", "consent", "geocoded_address", "gps_accuracy", "delivery_fee", "delivery_districts", "service_area")
        widgets = {"geocoded_address": forms.HiddenInput, "gps_accuracy": forms.HiddenInput, "seller_note": forms.Textarea(attrs={"rows":2,"maxlength":150})}
        labels = {"seller_note": _("Additional note (optional, 150 characters)"), "price": _("Selling price (INR)"), "locality": _("Village or town")}

    def __init__(self, *args, category, source=None, draft=None, **kwargs):
        super().__init__(*args, **kwargs)
        from .forms import PhotosField, MultiFileInput
        self.category, self.source, self.draft = category, source, draft
        for name in ("delivery_fee","delivery_districts","service_area"):
            self.fields[name].required = False
        self.fields["delivery_fee"].min_value = 0
        self.fields["delivery_fee"].widget.attrs.update(min=0,step="0.01")
        self.fields["delivery_fee"].label = _("Local delivery fee (₹ per seller order)")
        self.fields["delivery_districts"].help_text = _("Comma-separated district names in the listing state. Leave blank to deliver in your own district only.")
        self.fields["service_area"].label = _("Delivery area, lead time or transport conditions (optional)")
        if category == "COW":
            self.fields["fulfilment"].label = _("Handover options")
            self.fields["fulfilment"].choices = [("PICKUP",_("Buyer-arranged pickup")),("DELIVERY",_("Seller-arranged transport")),("BOTH",_("Either option"))]
            self.fields["delivery_fee"].widget = forms.HiddenInput()
            self.fields["delivery_districts"].widget = forms.HiddenInput()
        self.existing_photos = list(draft.images.all()) if draft else list(source.images.all()) if source else []
        chosen=self.data.get("cover") if self.is_bound else self.initial.get("cover")
        self.existing_photos.sort(key=lambda p: (str(p.pk)!=chosen) if chosen else (p.angle not in {"LEFT","RIGHT"}) if category=="COW" else False)
        self.fields["photos"] = PhotosField(required=False, label=_("Product photos"), widget=MultiFileInput(attrs={"accept":"image/jpeg,image/png,image/webp", "data-max-photos":C.PHOTO_LIMITS[category]}))
        self.fields["remove_photos"] = forms.MultipleChoiceField(required=False, choices=[(str(p.pk), str(i)) for i,p in enumerate(self.existing_photos,1)], widget=forms.CheckboxSelectMultiple)
        self.fields["cover"] = forms.ChoiceField(label=_("Cover photograph"), required=False, choices=[("", _("Default side view") if category == "COW" else _("First photograph"))] + [(str(p.pk), _("Photograph %(number)s") % {"number":i}) for i,p in enumerate(self.existing_photos,1)])
        if category == "COW":
            self.fields.pop("quantity")
            self.fields["price"] = forms.IntegerField(label=_("Selling price (INR)"), min_value=1000, max_value=100000000)
            self.photo_cards = []
            for slot, label in [("FRONT", _("Front View")), ("LEFT", _("Left Side View")), ("RIGHT", _("Right Side View")), ("REAR", _("Rear View")), ("EXTRA1", _("Additional photograph 1")), ("EXTRA2", _("Additional photograph 2"))]:
                self.fields["photo_"+slot] = PhotosField(required=False, label=label, widget=forms.FileInput(attrs={"accept":"image/jpeg,image/png,image/webp"}))
                self.fields["remove_"+slot] = forms.BooleanField(required=False)
                self.fields["assign_"+slot] = forms.ChoiceField(label=_("Use an existing photograph"), required=False, choices=[("", _("Keep current photograph"))]+[(str(p.pk), _("Photograph %(number)s") % {"number":i}) for i,p in enumerate(self.existing_photos,1)])
                self.photo_cards.append({"angle":slot,"guide":"img/guide-"+slot+".webp","field":self["photo_"+slot],"remove":self["remove_"+slot],"assign":self["assign_"+slot],"existing":next((p for p in self.existing_photos if getattr(p,"slot",p.angle)==slot),None)})
        elif source and source.listing.approved_id:
            self.fields["quantity"].required = False
        self.fields["price"].widget.attrs.update(inputmode="decimal", min=1000 if category == "COW" else "0.01")
        if source:
            self.initial["fulfilment"] = "BOTH" if source.delivery and source.pickup_available else "DELIVERY" if source.delivery else "PICKUP"
        if not source or source.generated_content:
            self.fields.pop("regenerate")

    def clean(self):
        data = super().clean()
        if data.get("price") is not None and data["price"] <= 0:
            self.add_error("price", _("Please enter a positive selling price."))
        data["photos"] = []
        data["retained_photos"] = self.existing_photos
        data["delivery"] = data.get("fulfilment") in ("DELIVERY", "BOTH")
        data["pickup_available"] = data.get("fulfilment") in ("PICKUP", "BOTH")
        if data.get("delivery_fee") is None:
            data["delivery_fee"] = self.source.delivery_fee if self.source and "delivery_fee" not in self.data else 0
        if data["delivery_fee"] < 0:
            self.add_error("delivery_fee", _("Delivery fee cannot be negative."))
        if self.category == "COW" or not data["delivery"]:
            data["delivery_fee"] = 0
            data["delivery_districts"] = ""
        elif not data.get("delivery_districts"):
            data["delivery_districts"] = (self.source.delivery_districts if self.source and "delivery_districts" not in self.data and self.source.state == data.get("state") else "") or data.get("district", "")
        if not data["delivery"]:
            data["service_area"] = ""
        if self.draft:
            from .drafts import photo_errors
            if self.category=="COW":
                present={p.angle for p in self.existing_photos}
                for angle in C.REQUIRED_ANGLES-present:
                    self.add_error("photo_"+angle,_("Please add the %(angle)s view.") % {"angle":_(angle.title())})
            for message in photo_errors(self.draft, submission=True):
                self.add_error(None, message)
        return data


class StructuredForm(forms.ModelForm):
    category = ""
    optional = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name in C.LABELS and name not in self.declared_fields:
                field.label=C.LABELS[name]

    def clean(self):
        data = normalize_detail(self.category, super().clean())
        for name, message in detail_errors(self.category, data).items():
            self.add_error(name, message)
        return data


class CowForm(StructuredForm):
    category = "COW"
    animal = cards(_("What are you selling?"), CowDetails._meta.get_field("animal").choices)
    breed = cards(_("Which breed is your cow?"), [(v, _("Don't know") if v == "UNKNOWN" else _(v)) for v in ("Gir", "Sahiwal", "Red Sindhi", "Tharparkar", "Rathi", "Kankrej", "Hariana", "Ongole", "Deoni", "Khillari", "Jersey", "Jersey Cross", "Holstein Friesian", "HF Cross", "Indigenous", "Crossbreed", "Other", "UNKNOWN")])
    age_range = cards(_("Approximately how old is your cow?"), C.AGES, False)
    lactation = cards(_("Is the cow currently giving milk?"), [("LACTATING", _("Yes, giving milk")), ("DRY", _("Currently dry")), ("HEIFER", _("Has not calved yet")), ("UNKNOWN", _("Don't know"))])
    health_status = cards(_("Does the cow have any known health problem?"), C.HEALTH)
    health_problem = cards(_("What problem does the seller know about?"), C.HEALTH_PROBLEMS, False)
    color = cards(_("Colour"), [(v,_(v)) for v in ("White","Black","Brown","Red","Grey","Mixed","Other")],False)
    vaccinated = forms.TypedChoiceField(label=_("Vaccinated (seller declaration)"), choices=[("", _("Don't know")), ("yes", _("Yes")), ("no", _("No"))], coerce=lambda v: {"yes":True,"no":False}.get(v), empty_value=None, required=False)
    feeding_types = forms.MultipleChoiceField(label=_("Feeding type"), required=False, choices=[(v, _(v)) for v in ("Grass", "Fodder", "Concentrate", "Grazing", "Other")], widget=forms.CheckboxSelectMultiple)
    milk_yield = forms.DecimalField(label=_("How much milk does your cow give every day?"), required=False, min_value=0, max_value=80, max_digits=5, decimal_places=2, help_text=_("Leave blank if you don't know."), widget=forms.NumberInput(attrs={"step":"0.5"}))
    weight = forms.DecimalField(label=_("Approximate weight in kg"),required=False,min_value=50,max_value=1200,max_digits=6,decimal_places=2)
    pregnancy_months = forms.IntegerField(label=_("Months pregnant"),required=False,min_value=0,max_value=10)
    lactation_number = forms.IntegerField(label=_("Number of calvings"),required=False,min_value=0,max_value=20)
    health_note = forms.CharField(label=_("Short health note"),required=False,max_length=150)
    age_months = forms.IntegerField(label=_("Exact age in months (optional)"), required=False, min_value=0, max_value=300)
    optional = ("color","weight","pregnancy","pregnancy_months","vaccinated","lactation_number","feeding_types","negotiable","tag","vet_exam","sale_reason","age_months")
    class Meta:
        model = CowDetails
        fields = ("animal","breed","age_range","lactation","milk_yield","health_status","health_problem","health_note","color","weight","pregnancy","pregnancy_months","vaccinated","lactation_number","feeding_types","negotiable","tag","vet_exam","sale_reason","age_months")
        widgets = {"vet_exam":forms.DateInput(attrs={"type":"date"}), "color":forms.Select(choices=[("",_("Not specified"))]+[(v,_(v)) for v in ("White","Black","Brown","Red","Grey","Mixed","Other")])}
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        if self.instance.breed and self.instance.breed not in dict(self.fields["breed"].choices):
            self.fields["breed"].choices += [(self.instance.breed,self.instance.breed)]
        if self.instance.vaccinated is not None:
            self.initial["vaccinated"] = "yes" if self.instance.vaccinated else "no"
    def clean_vet_exam(self):
        value = self.cleaned_data.get("vet_exam")
        if value and value > timezone.localdate():
            raise forms.ValidationError(_("The examination date cannot be in the future."))
        return value


class DairyForm(StructuredForm):
    category = "DAIRY"
    product_code = cards(_("What dairy product are you selling?"), C.PRODUCTS)
    packaged = forms.TypedChoiceField(label=_("Loose or packaged?"), choices=[("False",_("Loose")),("True",_("Packaged"))], coerce=lambda v:v=="True", widget=ChoiceCards)
    product_type = forms.CharField(label=_("Other product name"), required=False, max_length=70)
    unit = forms.ChoiceField(label=_("Measurement unit"), choices=[("L",_("litre")),("mL",_("ml")),("kg",_("kg")),("g",_("g")),("pack",_("custom pack"))])
    net_quantity = forms.DecimalField(label=_("Amount in one selling unit"), min_value=Decimal("0.01"), max_value=99999, max_digits=7, decimal_places=2, initial=1)
    producer = forms.CharField(label=_("Brand"), required=False, max_length=120)
    ingredients = forms.CharField(label=_("Ingredients and allergens"), required=False, max_length=400)
    availability_session = cards(_("When is the milk available?"), C.SESSIONS, False)
    treatment = cards(_("Milk treatment"), C.TREATMENTS, False)
    storage_code = cards(_("Storage"), C.STORAGE, False)
    optional = ("min_order", "milk_source")
    class Meta:
        model = DairyDetails
        fields = ("product_code","product_type","packaged","unit","net_quantity","availability_session","collection_date","treatment","manufactured","expiry","storage_code","storage_note","producer","ingredients","min_order","milk_source")
        widgets = {name:forms.DateInput(attrs={"type":"date"}) for name in ("collection_date","manufactured","expiry")}
        labels = {"manufactured":_("Preparation or packing date"),"collection_date":_("Collection or milking date"),"expiry":_("Seller-declared use-by or best-before date")}
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["milk_source"].required=False
        self.fields["min_order"].required=False
        from .models import SiteSetting
        self.fields["collection_date"].help_text=_("Confirm actual availability today. Marketplace availability ends within %(hours)s hours or at midnight, whichever is earlier. This is not a food-safety shelf life.") % {"hours":min(24,SiteSetting.number("fresh_milk_hours",12))}
    def clean_min_order(self):
        return self.cleaned_data.get("min_order") or 1


class EquipmentForm(StructuredForm):
    category = "EQUIPMENT"
    equipment_code = cards(_("What equipment are you selling?"), C.EQUIPMENT)
    equipment_type = forms.CharField(label=_("Other equipment name"), max_length=80, required=False)
    condition = cards(_("What is its condition?"), EquipmentDetails._meta.get_field("condition").choices)
    working_status = cards(_("Is it working?"), C.WORKING)
    damage_status = cards(_("Does it have known damage?"), C.DAMAGE)
    problem = cards(_("What needs attention?"), C.PROBLEMS, False)
    brand = forms.CharField(label=_("Brand"), max_length=80, required=False)
    model_name = forms.CharField(label=_("Model"), max_length=80, required=False)
    year = forms.IntegerField(label=_("Manufacturing year"),required=False,min_value=1900,max_value=timezone.localdate().year)
    problem_note = forms.CharField(label=_("Short problem description"),required=False,max_length=150)
    optional = ("brand","model_name","year","horsepower","usage_hours","capacity","power","compatibility","invoice_available","warranty_available","negotiable")
    class Meta:
        model = EquipmentDetails
        fields = ("equipment_code","equipment_type","condition","working_status","damage_status","problem","problem_note","brand","model_name","year","horsepower","usage_hours","capacity","power","compatibility","invoice_available","warranty_available","negotiable")
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["compatibility"].required=False


def listing_sections(base, detail, category):
    identity = {"COW":("animal","breed"),"DAIRY":("product_code","product_type","packaged"),"EQUIPMENT":("equipment_code","equipment_type",)}[category]
    essentials = [name for name in detail.fields if name not in identity and name not in detail.optional]
    common = [name for name in ("price","quantity","fulfilment") if name in base.fields]
    return [("identity", _("Product details"), [detail[n] for n in (*identity, *essentials)]), ("details", _("Photographs"), []), ("price-location", _("Price and location"), [base[n] for n in common]), ("preview", _("Check your listing"), [base[n] for n in ("seller_note","regenerate","consent") if n in base.fields])]
