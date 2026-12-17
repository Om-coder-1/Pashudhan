import io
import uuid
from decimal import Decimal

from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from django import forms
from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from config.india import STATE_OPTIONS
from config.locations import MapFormMixin

from .models import ListingImage, Category, CowDetails, DairyDetails, EquipmentDetails, Order, Review, Revision


class DateInput(forms.DateInput):
    input_type = "date"


class DateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"


class MultiFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


def pdf_file(file):
    if file:
        first = file.read(8)
        file.seek(max(file.size - 2048, 0))
        end = file.read()
        if file.size > 5 * 1024 * 1024 or not first.startswith(b"%PDF-") or b"%%EOF" not in end:
            raise forms.ValidationError(_("Upload a valid PDF up to 5 MB."))
        file.seek(0)
        try:
            reader = PdfReader(file, strict=True)
            if reader.is_encrypted or not 1 <= len(reader.pages) <= 100:
                raise ValueError("Unsupported PDF")
        except (ValueError, PdfReadError, KeyError, OSError) as error:
            raise forms.ValidationError(_("Upload an unlocked PDF with one to 100 readable pages.")) from error
        file.seek(0)
        file.name = f"{uuid.uuid4().hex}.pdf"
    return file


def normalized_photo(file):
    if not 0 < file.size <= 4 * 1024 * 1024:
        raise forms.ValidationError(_("Each photo must be 4 MB or smaller."))
    try:
        with Image.open(file) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise forms.ValidationError(_("Please upload JPG, PNG or WebP photos only."))
            if not (50 <= image.width <= 7000 and 50 <= image.height <= 7000) or image.width * image.height > 20_000_000:
                raise forms.ValidationError(_("Invalid image dimensions."))
            oriented = ImageOps.exif_transpose(image)
            if oriented.mode in {"RGBA", "LA"} or "transparency" in oriented.info:
                rgba = oriented.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = oriented.convert("RGB")
            image.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
            encoded = io.BytesIO()
            image.save(encoded, format="JPEG", quality=86, optimize=True)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise forms.ValidationError(_("One of the images could not be read.")) from exc
    if encoded.tell() > 4 * 1024 * 1024:
        raise forms.ValidationError(_("Each photo must be 4 MB or smaller."))
    return ContentFile(encoded.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


class PhotosField(forms.FileField):
    maximum = 12

    def clean(self, data, initial=None):
        if not data:
            return []
        if not isinstance(data, (list, tuple)):
            data = [data]
        if len(data) > self.maximum:
            raise forms.ValidationError(_("Upload at most %(count)s images.") % {"count": self.maximum})
        return [normalized_photo(forms.FileField.clean(self, file)) for file in data]


from .listing_forms import ListingForm, CowForm, DairyForm, EquipmentForm, listing_sections
DETAIL_FORMS = {Category.COW: CowForm, Category.DAIRY: DairyForm, Category.EQUIPMENT: EquipmentForm}
DETAIL_ACCESSORS = {Category.COW: "cow", Category.DAIRY: "dairy", Category.EQUIPMENT: "equipment"}


class SellerEvidenceForm(forms.Form):
    business_name = forms.CharField(label=_("Farm or business name"), max_length=120, required=False)
    evidence = forms.FileField(label=_("Seller verification evidence (private PDF)"))

    def clean_evidence(self):
        return pdf_file(self.cleaned_data["evidence"])


class AssistedSellerForm(forms.Form):
    seller = forms.EmailField(label=_("Seller email"))
    consent = forms.CharField(label=_("Record of seller consent"), max_length=250)


from .listing_choices import CORRECTIONS

class DecisionForm(forms.Form):
    correction_reasons = forms.MultipleChoiceField(label=_("Corrections needed"),required=False,choices=CORRECTIONS,widget=forms.CheckboxSelectMultiple)
    photo_checks = forms.MultipleChoiceField(required=False, widget=forms.CheckboxSelectMultiple, choices=[("FRONT", _("Front view is clear.")), ("LEFT", _("Left side view is clear.")), ("RIGHT", _("Right side view is clear.")), ("REAR", _("Rear view is clear.")), ("SAME", _("Photographs appear to show the same animal.")), ("CLEAR", _("Photographs are sufficiently clear for visual assessment."))])
    replacement_angles = forms.MultipleChoiceField(label=_("Photographs requiring replacement"), required=False, widget=forms.CheckboxSelectMultiple, choices=ListingImage._meta.get_field("angle").choices)

    decision = forms.ChoiceField(label=_("Decision"), choices=Review.Decision)
    notes = forms.CharField(label=_("Reviewer remarks"), widget=forms.Textarea(attrs={"rows": 4}),
                            max_length=600, required=False)

    def clean(self):
        data = super().clean()
        if data.get("correction_reasons") and not data.get("notes"):
            data["notes"] = "; ".join(str(dict(CORRECTIONS)[code]) for code in data["correction_reasons"])
        if data.get("decision") in {Review.Decision.REJECTED, Review.Decision.CHANGES} and len(data.get("notes", "")) < 6:
            self.add_error("notes", _("Explain the rejection in at least 6 characters."))
        return data


class ReasonForm(forms.Form):
    reason = forms.CharField(label=_("Reason or details"), max_length=1500, widget=forms.Textarea(attrs={"rows":4}))


class CheckoutForm(MapFormMixin, forms.Form):
    map_targets = {"address":"address","district":"district","state":"state"}
    key = forms.UUIDField(widget=forms.HiddenInput)
    fulfilment = forms.ChoiceField(label=_("Fulfilment"), choices=Order.Fulfilment)
    saved_address = forms.ModelChoiceField(label=_("Saved delivery address"), queryset=None, required=False)
    address = forms.CharField(label=_("One-time delivery address"), max_length=350, required=False)
    state = forms.ChoiceField(label=_("Delivery state or union territory"), choices=STATE_OPTIONS, required=False)
    district = forms.CharField(label=_("Delivery district for a one-time address"), max_length=60, required=False)
    acknowledge = forms.BooleanField(label=_("I will pay at pickup or on delivery"))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["saved_address"].queryset = user.addresses.filter(active=True).order_by("label")

    def clean(self):
        data = super().clean()
        if data.get("saved_address"):
            data["address"] = data["saved_address"].delivery_line
            data["district"] = data["saved_address"].district
            data["state"] = data["saved_address"].state
            data["map_point"] = data["saved_address"].map_point
        if data.get("fulfilment") == Order.Fulfilment.DELIVERY and not data.get("state"):
            self.add_error("state", _("Select the state or union territory for this address."))
        if data.get("fulfilment") == Order.Fulfilment.DELIVERY and not data.get("district"):
            self.add_error("district", _("Enter a delivery district or choose a saved address."))
        if data.get("fulfilment") == Order.Fulfilment.DELIVERY and not data.get("address"):
            self.add_error("address", _("A delivery address is required."))
        return data


class QuantityForm(forms.Form):
    quantity = forms.IntegerField(label=_("Quantity"), min_value=1, max_value=100000)


class CowRequestForm(MapFormMixin, forms.Form):
    map_targets = {"area":"location"}
    amount = forms.DecimalField(label=_("Offer (INR)"), min_value=1000, max_value=100000000, max_digits=11, decimal_places=2)
    purpose = forms.ChoiceField(label=_("Lawful purchase purpose"), choices=CowDetails.Purpose)
    location = forms.CharField(label=_("Your district or locality"), max_length=100)
    message = forms.CharField(label=_("Message to seller"), max_length=1000, widget=forms.Textarea(attrs={"rows":3}))


class OfferForm(forms.Form):
    amount = forms.DecimalField(label=_("Offer (INR)"), min_value=1000, max_value=100000000, max_digits=11, decimal_places=2)


class InspectionForm(MapFormMixin, forms.Form):
    map_targets = {"address":"place"}
    map_point_field = "inspection_map_point"
    at = forms.DateTimeField(label=_("Inspection date and time"), widget=DateTimeInput())
    place = forms.CharField(label=_("Inspection location shared with the buyer"), max_length=250)

    def clean_at(self):
        at = self.cleaned_data["at"]
        if at <= timezone.now():
            raise forms.ValidationError(_("Choose a future inspection time."))
        return at


class ReservationForm(forms.Form):
    until = forms.DateTimeField(label=_("Hold until"), widget=DateTimeInput())


class TransportForm(MapFormMixin, forms.Form):
    map_targets = {"address":"place"}
    method = forms.ChoiceField(label=_("Transport responsibility"), choices=[("PICKUP", _("Buyer-arranged pickup")), ("DELIVERY", _("Seller-arranged transport"))])
    at = forms.DateTimeField(label=_("Handover date and time"), widget=DateTimeInput())
    place = forms.CharField(label=_("Agreed handover address"), max_length=350)
    fee = forms.DecimalField(label=_("Agreed transport fee (INR)"), min_value=0, max_digits=10, decimal_places=2, initial=0)


class FulfilmentForm(forms.Form):
    at = forms.DateTimeField(label=_("Expected pickup or delivery time"), widget=DateTimeInput(), required=False)
    note = forms.CharField(label=_("Collection or delivery instructions / tracking reference"), max_length=350, required=False)


class MessageForm(forms.Form):
    body = forms.CharField(label=_("Message"), max_length=3000, widget=forms.Textarea(attrs={"rows":3}))


class RatingForm(forms.Form):
    stars = forms.TypedChoiceField(label=_("Stars"), choices=[(n, str(n)) for n in range(1,6)], coerce=int)
    body = forms.CharField(label=_("Your review"), max_length=1500, widget=forms.Textarea(attrs={"rows":4}))
