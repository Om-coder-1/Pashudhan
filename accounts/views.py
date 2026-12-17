from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login as sign_in, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _, override
from django.views.decorators.http import require_POST

from market.models import AuditEvent, CowRequest, Listing, Order, Review
from market.services import hold_for_account_change
from .forms import AddressForm, EmailForm, InviteAcceptForm, LoginForm, ProfileFields, ReviewerRegistrationForm, SignupForm
from .models import AccountToken, Address, Profile, User
from .security import allowed, digest, issue_token, local_verification_enabled, rate_limit


def form_page(request, title, form, button, **context):
    return render(request, "accounts/form.html", {"title": title, "form": form, "button": button, **context})


def sync_language(response, language):
    response.set_cookie(settings.LANGUAGE_COOKIE_NAME, language, max_age=settings.LANGUAGE_COOKIE_AGE,
                        secure=settings.LANGUAGE_COOKIE_SECURE, samesite="Lax")
    return response


def token_email(request, subject, route, token, email):
    link = request.build_absolute_uri(reverse(route, args=[token]))
    send_mail(subject, link, settings.DEFAULT_FROM_EMAIL, [email], fail_silently=False)


def verification_email(request, user):
    raw = issue_token(AccountToken.Purpose.VERIFY, user.email, user=user)
    with override(user.profile.language if hasattr(user,"profile") else settings.LANGUAGE_CODE):
        token_email(request, _("Verify your Pashudhan email"), "verify", raw, user.email)
    return raw


@rate_limit("signup", 6, 600)
def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        try:
            with transaction.atomic():
                user = User.objects.create_user(email, email, form.cleaned_data["password1"])
                profile = form.save_profile(user)
                profile.consent_at = timezone.now()
                profile.save(update_fields=["consent_at"])
        except IntegrityError:
            form.add_error("email", _("This email cannot be used."))
        else:
            if not settings.REQUIRE_EMAIL_VERIFICATION:
                sign_in(request,user)
                request.session.set_expiry(0)
                messages.success(request,_("Account created. You can start buying or selling."))
                return sync_language(redirect("dashboard"),profile.language)
            raw = verification_email(request, user)
            if local_verification_enabled(request):
                request.session["local_signup_verify"] = raw
            messages.success(request, _("Account created. Open the verification link to activate buying and selling."))
            return sync_language(redirect("login"), profile.language)
    return form_page(request, _("Create account"), form, _("Create account"), auth_kind="signup")


@rate_limit("login", 12, 300)
def login(request, role=None):
    if request.user.is_authenticated:
        if role is None or request.user.role == role:
            return redirect("dashboard")
        route = "admin_login" if role == User.Role.ADMIN else "reviewer_login"
        return form_page(request,_("Sign out to switch accounts"),None,_("Sign out"),staff_signout=route)
    form = LoginForm(request.POST or None)
    destination = request.POST.get("next") or request.GET.get("next") or ""
    if destination and (
        not destination.startswith("/") or destination.startswith("//") or
        not url_has_allowed_host_and_scheme(destination,{request.get_host()},require_https=request.is_secure())
    ):
        destination = ""
    if request.method == "POST" and form.is_valid():
        user = authenticate(request, username=form.cleaned_data["email"].strip().casefold(),
                            password=form.cleaned_data["password"])
        if user and (role is None or user.role == role):
            sign_in(request, user)
            request.session.set_expiry(1209600 if form.cleaned_data["remember"] and user.role == User.Role.USER else 0)
            response = redirect(destination or "dashboard")
            return sync_language(response, user.profile.language) if hasattr(user, "profile") else response
        form.add_error(None, _("The email or password is incorrect for this sign-in."))
    title = {User.Role.ADMIN: _("Administrator sign in"), User.Role.REVIEWER: _("Reviewer sign in")}.get(role, _("Sign in"))
    raw = request.session.get("local_signup_verify") if role is None and local_verification_enabled(request) else None
    response = form_page(request, title, form, _("Sign in"), auth_kind="login", next_url=destination, staff_role=role,
                         local_verify_link=reverse("verify",args=[raw]) if raw else "")
    if raw:
        response["Cache-Control"] = "no-store"
    return response


@require_POST
def sign_out(request):
    logout(request)
    destination = request.POST.get("staff_destination")
    return redirect(destination if destination in {"admin_login","reviewer_login","reviewer_register"} else "home")


@rate_limit("resend", 5, 900)
def resend(request):
    if not settings.REQUIRE_EMAIL_VERIFICATION:
        raise Http404
    form = EmailForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = User.objects.filter(email=form.cleaned_data["email"].casefold(), is_active=True, email_verified=False).first()
        recent = timezone.now() - timedelta(seconds=60)
        if user and not AccountToken.objects.filter(user=user, purpose="VERIFY", created_at__gt=recent).exists():
            verification_email(request, user)
        messages.info(request, _("If the account needs verification, a new link has been prepared."))
        return redirect("login")
    return form_page(request, _("Resend verification"), form, _("Send link"))


@rate_limit("verify", 16, 600)
def verify(request, raw):
    token = AccountToken.objects.filter(digest=digest(raw), purpose="VERIFY", used_at__isnull=True,
                                        expires_at__gt=timezone.now()).select_related("user").first()
    if not token or not token.user or not token.user.is_active or token.user.email != token.email:
        raise Http404
    if request.method == "POST":
        with transaction.atomic():
            user = User.objects.get(pk=token.user_id)
            if not user.is_active or user.email != token.email or not AccountToken.objects.filter(
                pk=token.pk, used_at__isnull=True, expires_at__gt=timezone.now()
            ).update(used_at=timezone.now()):
                raise Http404
            user.email_verified = True
            user.save(update_fields=["email_verified"])
            AccountToken.objects.filter(user=user, purpose="VERIFY", used_at__isnull=True).update(used_at=timezone.now())
        if request.session.get("local_signup_verify") == raw:
            request.session.pop("local_signup_verify",None)
        messages.success(request, _("Email address verified."))
        return redirect("dashboard" if request.user.is_authenticated else "login")
    return form_page(request, _("Verify your email"), None, _("Verify email"))


@rate_limit("invite", 12, 600)
def accept_invite(request, raw):
    if request.user.is_authenticated:
        raise PermissionDenied(_("Sign out before accepting a reviewer invitation."))
    token = AccountToken.objects.filter(digest=digest(raw), purpose="INVITE", used_at__isnull=True,
                                        expires_at__gt=timezone.now()).first()
    if not token:
        raise Http404
    user = User.objects.filter(email=token.email).first() or User(email=token.email, username=token.email)
    form = InviteAcceptForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            row = AccountToken.objects.filter(pk=token.pk, used_at__isnull=True, expires_at__gt=timezone.now()).first()
            if not row:
                raise Http404
            user = User.objects.filter(email=token.email).first() or User(email=token.email, username=token.email)
            has_conflict = user.pk and (
                user.pk != row.user_id or user.role != User.Role.USER or not user.is_active
                or user.listings.exclude(state__in=["DRAFT","SOLD","WITHDRAWN","EXPIRED","REJECTED"]).exists()
                or Order.objects.filter(buyer=user).exclude(state__in=["COMPLETED","CANCELLED","EXPIRED","REJECTED"]).exists()
                or Order.objects.filter(seller=user).exclude(state__in=["COMPLETED","CANCELLED","EXPIRED","REJECTED"]).exists()
                or CowRequest.objects.filter(buyer=user).filter(state__in=["OPEN","COUNTERED","AGREED","RESERVED","PURCHASE","DISPUTED"]).exists()
                or CowRequest.objects.filter(seller=user).filter(state__in=["OPEN","COUNTERED","AGREED","RESERVED","PURCHASE","DISPUTED"]).exists()
            )
            if has_conflict or (row.user_id and user.pk != row.user_id):
                form.add_error(None, _("This account is currently ineligible for reviewer appointment."))
            else:
                user.first_name, _space, user.last_name = form.cleaned_data["full_name"].partition(" ")
                user.role = User.Role.REVIEWER
                user.email_verified = True
                user.session_version += 1
                user.set_password(form.cleaned_data["new_password1"])
                user.save()
                Profile.objects.get_or_create(user=user)
                row.used_at = timezone.now()
                row.save(update_fields=["used_at"])
                AuditEvent.objects.create(actor=row.issuer, action="reviewer_appointed", entity="User", entity_id=user.pk)
                messages.success(request, _("Reviewer account activated."))
                return redirect("reviewer_login")
    return form_page(request, _("Accept reviewer invitation"), form, _("Activate reviewer account"))


@require_POST
@allowed(User.Role.USER)
def switch_mode(request):
    mode = request.POST.get("mode")
    if mode not in {"BUYER", "SELLER"}:
        return HttpResponseBadRequest(_("Invalid marketplace mode."))
    request.session["market_mode"] = mode
    return redirect("seller_dashboard" if mode == "SELLER" else "buyer_dashboard")


@login_required
def dashboard(request):
    if request.user.role == User.Role.ADMIN:
        return redirect("admin_dashboard")
    if request.user.role == User.Role.REVIEWER:
        return redirect("reviewer_dashboard")
    return redirect("seller_dashboard" if request.session.get("market_mode") == "SELLER" else "buyer_dashboard")


@login_required
def profile(request):
    user = request.user
    profile, _created = Profile.objects.get_or_create(user=user)
    initial = {key: getattr(profile, key) for key in ("phone","language","state","district","locality","taluka","pin","address")}
    initial["full_name"] = user.get_full_name()
    form = ProfileFields(request.POST or None, initial=initial, map_initial=profile.map_point)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save_profile(user)
        messages.success(request, _("Profile updated."))
        return sync_language(redirect("profile"), form.cleaned_data["language"])
    return form_page(request, _("Account profile"), form, _("Save profile"), auth_kind="profile")


@allowed()
@rate_limit("email-change", 5, 600)
def change_email(request):
    from django.contrib.auth.forms import PasswordChangeForm
    form = EmailForm(request.POST or None)
    form.fields["password"] = PasswordChangeForm.base_fields["old_password"]
    user = request.user
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip().casefold()
        if not user.check_password(form.cleaned_data["password"]):
            form.add_error("password", _("Incorrect password."))
        elif email == user.email or User.objects.filter(email=email).exists():
            form.add_error("email", _("This email cannot be used."))
        else:
            try:
                with transaction.atomic():
                    user.email = user.username = email
                    user.email_verified = False
                    user.session_version += 1
                    user.save(update_fields=["email", "username", "email_verified", "session_version"])
            except IntegrityError:
                form.add_error("email", _("This email cannot be used."))
            else:
                logout(request)
                if settings.REQUIRE_EMAIL_VERIFICATION:
                    verification_email(request, user)
                    messages.info(request, _("Open the verification link for your new email."))
                else:
                    messages.success(request, _("Email address updated. Sign in with your new email."))
                return redirect("login")
    return form_page(request, _("Change email"), form, _("Change email"))


@require_POST
@allowed(User.Role.USER)
@transaction.atomic
def close_account(request):
    if not request.user.check_password(request.POST.get("password", "")):
        raise PermissionDenied(_("Incorrect password."))
    user = request.user
    user.is_active = False
    user.closed_at = timezone.now()
    user.session_version += 1
    user.save(update_fields=["is_active","closed_at","session_version"])
    hold_for_account_change(user, user)
    logout(request)
    messages.success(request, _("Account closed."))
    return redirect("home")


@require_POST
def language(request):
    code = request.POST.get("language")
    if code not in dict(settings.LANGUAGES):
        return HttpResponseBadRequest(_("Invalid language."))
    if request.user.is_authenticated:
        Profile.objects.update_or_create(user=request.user, defaults={"language": code})
    from django.utils.http import url_has_allowed_host_and_scheme
    target = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(target, {request.get_host()}, require_https=request.is_secure()):
        target = "/"
    from urllib.parse import urlsplit
    from django.urls import resolve, Resolver404
    try:
        match=resolve(urlsplit(target).path)
        if match.url_name in {"listing_submit","listing_withdraw","review_claim","order_transition","cart_change","favorite_toggle","switch_mode","language","compare_change","cow_action"}:
            target="/dashboard/"
    except Resolver404:
        target="/"
    return sync_language(redirect(target), code)


@allowed(User.Role.USER)
def addresses(request):
    rows=request.user.addresses.filter(active=True).order_by("label")
    return render(request,"accounts/addresses.html",{"addresses":rows})


@allowed(User.Role.USER,verified=True)
@rate_limit("addresses",20,300)
def edit_address(request,pk=None):
    address=Address.objects.filter(user=request.user,pk=pk,active=True).first() if pk else None
    if pk and not address:
        raise Http404
    form=AddressForm(request.POST or None,instance=address,initial=None if address else {"state":getattr(getattr(request.user,"profile",None),"state","")})
    if request.method=="POST" and form.is_valid():
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            if not address and request.user.addresses.filter(active=True).count()>=10:
                form.add_error(None,_("You can save up to ten delivery addresses."))
            else:
                row=form.save(commit=False)
                row.user=request.user
                row.save()
                return redirect("addresses")
    return form_page(request,_("Delivery address"),form,_("Save address"))


@require_POST
@allowed(User.Role.USER,verified=True)
def remove_address(request,pk):
    if not Address.objects.filter(user=request.user,pk=pk,active=True).update(active=False,updated_at=timezone.now()):
        raise Http404
    return redirect("addresses")


@require_POST
@allowed(User.Role.USER)
@rate_limit("local-email-verify",8,600)
def local_verify(request):
    if not local_verification_enabled(request):
        raise Http404
    if request.user.email_verified:
        return redirect("dashboard")
    raw = issue_token(AccountToken.Purpose.VERIFY,request.user.email,user=request.user)
    response = redirect("verify",raw)
    response["Cache-Control"] = "no-store"
    return response


def staff_access(request):
    return render(request,"accounts/staff_access.html")


@rate_limit("reviewer-registration",12,600)
def reviewer_register(request):
    if request.user.is_authenticated:
        return form_page(request,_("Sign out to switch accounts"),None,_("Sign out"),
                         staff_signout="reviewer_register")
    form = ReviewerRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        raw = form.cleaned_data["invitation"]
        if AccountToken.objects.filter(digest=digest(raw),purpose=AccountToken.Purpose.INVITE,
                                       used_at__isnull=True,expires_at__gt=timezone.now()).exists():
            response = redirect("accept_invite",raw)
            response["Cache-Control"] = "no-store"
            return response
        form.add_error("invitation",_("This invitation is invalid or has expired."))
    return form_page(request,_("Listing Reviewer registration"),form,_("Continue"),
                     auth_kind="reviewer_register")
