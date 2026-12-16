import re

from django import forms
from django.conf import settings
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from config.india import STATE_OPTIONS
from config.locations import MapFormMixin

from .models import Address, Profile, User


class ProfileFields(MapFormMixin, forms.Form):
    location_fields = ("state","district","locality","taluka","pin","address")

    @property
    def basic_fields(self):
        return [field for field in self.visible_fields() if field.name not in (*self.location_fields,"accept_terms")]

    @property
    def address_fields(self):
        return [self[name] for name in self.location_fields]

    map_targets = {key:key for key in ("state","district","locality","taluka","pin","address")}
    full_name = forms.CharField(label=_("Full name"), max_length=150)
    phone = forms.CharField(label=_("Phone number"), max_length=16)
    language = forms.ChoiceField(label=_("Language"), choices=settings.LANGUAGES)
    state = forms.ChoiceField(label=_("State or union territory"), choices=STATE_OPTIONS, required=False)
    district = forms.CharField(label=_("District"), max_length=60, required=False)
    locality = forms.CharField(label=_("Town or locality"), max_length=100, required=False)
    taluka = forms.CharField(label=_("Taluka"), max_length=80, required=False)
    pin = forms.RegexField(label=_("PIN code"), regex=r"^[1-9]\d{5}$", max_length=6, required=False)
    address = forms.CharField(label=_("Private address"), max_length=160, required=False)

    def clean(self):
        data = super().clean()
        if (data.get("district") or data.get("locality") or data.get("map_point")) and not data.get("state"):
            self.add_error("state", _("Select the state or union territory for this address."))
        return data

    def clean_phone(self):
        value = re.sub(r"[\s-]", "", self.cleaned_data["phone"])
        if not re.fullmatch(r"(?:\+91)?[6-9]\d{9}", value):
            raise ValidationError(_("Enter a valid Indian mobile number."))
        return value

    def save_profile(self, user):
        name = self.cleaned_data["full_name"]
        first, _, last = name.partition(" ")
        user.first_name, user.last_name = first, last
        user.save(update_fields=["first_name", "last_name"])
        values = {key: self.cleaned_data[key] for key in ("phone","language","state","district","locality","taluka","pin","address")}
        values["map_point"] = self.cleaned_data["map_point"]
        return Profile.objects.update_or_create(user=user, defaults=values)[0]


class SignupForm(ProfileFields):
    email = forms.EmailField(label=_("Email address"))
    password1 = forms.CharField(label=_("Password"), widget=forms.PasswordInput)
    password2 = forms.CharField(label=_("Confirm password"), widget=forms.PasswordInput)
    accept_terms = forms.BooleanField(label=_("I accept the Terms and Privacy Policy"))


    field_order = ["full_name","email","phone","password1","password2","language","state","district","taluka","locality","pin","address","accept_terms"]

    def clean_email(self):
        value = self.cleaned_data["email"].strip().casefold()
        if User.objects.filter(email=value).exists():
            raise ValidationError(_("This email cannot be used. If you already have an account, sign in or reset your password."))
        return value

    def clean(self):
        data = super().clean()
        password = data.get("password1")
        if password and data.get("password2") != password:
            self.add_error("password2", _("Passwords must match."))
        if password:
            candidate = User(username=data.get("email",""), email=data.get("email",""),
                             first_name=data.get("full_name",""))
            try:
                validate_password(password, candidate)
            except ValidationError as error:
                self.add_error("password1", error)
        return data


class LoginForm(forms.Form):
    email = forms.EmailField(label=_("Email address"), widget=forms.EmailInput(attrs={"autocomplete":"username"}))
    password = forms.CharField(label=_("Password"), widget=forms.PasswordInput(attrs={"autocomplete":"current-password"}))
    remember = forms.BooleanField(label=_("Remember me on this device"), required=False)


class EmailForm(forms.Form):
    email = forms.EmailField(label=_("Email address"))


class InviteAcceptForm(SetPasswordForm):
    full_name = forms.CharField(label=_("Full name"), max_length=150)
    field_order = ["full_name","new_password1","new_password2"]


class AddressForm(MapFormMixin, forms.ModelForm):
    map_targets = {"street":"line","state":"state","district":"district","taluka":"taluka","locality":"locality","pin":"pin"}

    def save(self, commit=True):
        row = super().save(commit=False)
        row.map_point = self.cleaned_data["map_point"]
        if commit:
            row.save()
        return row

    label = forms.CharField(label=_("Address label"),max_length=70)
    state = forms.ChoiceField(label=_("State or union territory"), choices=STATE_OPTIONS)
    line = forms.CharField(label=_("Street and house number"),max_length=160,required=False)
    district = forms.CharField(label=_("District"),max_length=60)
    taluka = forms.CharField(label=_("Taluka"),max_length=80,required=False)
    locality = forms.CharField(label=_("Town or locality"),max_length=90)
    pin = forms.RegexField(label=_("PIN code"),regex=r"^[1-9]\d{5}$",max_length=6,required=False)

    class Meta:
        model = Address
        fields = ["label","line","state","district","taluka","locality","pin"]


class ReviewerRegistrationForm(forms.Form):
    invitation = forms.CharField(label=_("Invitation code or link"), max_length=300)

    def clean_invitation(self):
        value = self.cleaned_data["invitation"].strip().rstrip("/").rsplit("/",1)[-1]
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}",value):
            raise ValidationError(_("Enter the invitation code or link from your administrator."))
        return value
