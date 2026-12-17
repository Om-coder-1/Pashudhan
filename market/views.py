import csv
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Q, Sum
from django.http import FileResponse, Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from config.india import STATE_CHOICES, STATE_OPTIONS
from accounts.models import AccountToken, SellerVerification, User
from accounts.security import allowed, email_is_eligible, issue_token, rate_limit
from accounts.views import form_page, token_email
from . import services as svc
from .forms import (
    AssistedSellerForm, CheckoutForm, CowRequestForm, DecisionForm, DETAIL_ACCESSORS, DETAIL_FORMS,
    InspectionForm, ReservationForm, TransportForm, FulfilmentForm, ListingForm, MessageForm, OfferForm, QuantityForm, RatingForm, ReasonForm, SellerEvidenceForm,
    listing_sections,
)
from .models import (
    AuditEvent, CartItem, Case, Category, Conversation, CowRequest, Evidence, Favorite,
    Listing, ListingImage, MasterData, Message, Notice, Order, OrderItem, Rating, Review,
    SiteSetting, public_listings,
)

USER, REVIEWER, ADMIN = User.Role.USER, User.Role.REVIEWER, User.Role.ADMIN
buyer_only = allowed(USER, mode="BUYER", verified=True)
seller_only = allowed(USER, mode="SELLER", verified=True)
reviewer_only = allowed(REVIEWER, verified=True)
admin_only = allowed(ADMIN)

CATEGORY_META = {
    "cows": (Category.COW, "cows", "img/cows.webp"),
    "dairy": (Category.DAIRY, "dairy", "img/dairy.webp"),
    "equipment": (Category.EQUIPMENT, "tractor", "img/equipment.webp"),
}


def categories():
    copy = {
        Category.COW: (_("Cow Marketplace"), _("Browse dairy and breeding cows, compare details and arrange an inspection.")),
        Category.DAIRY: (_("Dairy Products"), _("Shop cow milk, ghee, paneer and more from local producers.")),
        Category.EQUIPMENT: (_("Farm Equipment"), _("Find milking machines, farm tools and equipment for everyday work.")),
    }
    return [{"slug": slug, "code": value, "icon": icon, "image": image, "title": copy[value][0], "description": copy[value][1]}
            for slug, (value, icon, image) in CATEGORY_META.items()]


def page_for(request, query, size=12):
    return Paginator(query, size).get_page(request.GET.get("page"))


def home(request):
    approved = public_listings().order_by("-created_at")
    featured = [item for category in Category if (item := approved.filter(category=category).first())]
    return render(request, "market/home.html", {"categories": categories(), "featured": featured or [],
        "recent": list(approved.exclude(pk__in=[item.pk for item in featured])[:4]),
        "approved_count": approved.count()})


def catalog(request, slug=None):
    svc.release_due_reservations()
    if slug and slug not in CATEGORY_META:
        raise Http404
    category = CATEGORY_META[slug][0] if slug else request.GET.get("category")
    if not slug and category in Category.values:
        slug = next(key for key, value in CATEGORY_META.items() if value[0] == category)
    title = next((row["title"] for row in categories() if row["code"] == category), _("Marketplace"))
    query = public_listings(include_reserved=True)
    if request.GET.get("availability") == "available":
        query = query.filter(state=Listing.State.PUBLISHED)
    elif request.GET.get("availability") == "reserved":
        query = query.filter(state=Listing.State.RESERVED)
    search = request.GET.get("q", "").strip()[:100]
    district = request.GET.get("district", "").strip()[:60]
    state = request.GET.get("state", "").strip()[:55]
    if category in Category.values:
        query = query.filter(category=category)
    if search:
        from .listing_choices import PRODUCTS, EQUIPMENT
        from django.utils.translation import override
        for word in search.split()[:8]:
            product_codes=set();equipment_codes=set()
            for language in ("en","hi","mr"):
                with override(language):
                    product_codes.update(code for code,label in PRODUCTS if word.casefold() in str(label).casefold())
                    equipment_codes.update(code for code,label in EQUIPMENT if word.casefold() in str(label).casefold())
            query = query.filter(Q(approved__dairy__product_code__in=product_codes)|Q(approved__equipment__equipment_code__in=equipment_codes)|Q(approved__title__icontains=word) | Q(approved__description__icontains=word) |
                Q(approved__cow__breed__icontains=word) | Q(approved__locality__icontains=word) |
                Q(approved__district__icontains=word) | Q(approved__state__icontains=word) | Q(approved__dairy__product_type__icontains=word) |
                Q(approved__equipment__equipment_type__icontains=word) | Q(approved__equipment__brand__icontains=word) | Q(approved__equipment__equipment_code__icontains=word) | Q(approved__dairy__product_code__icontains=word))
    if state:
        query = query.filter(approved__state=state)
    if district:
        query = query.filter(approved__district__iexact=district)
    for key, column in {
        "minimum":"approved__price__gte", "maximum":"approved__price__lte",  "min_yield":"approved__cow__milk_yield__gte",
    }.items():
        try:
            value = Decimal(request.GET.get(key, ""))
            if value.is_finite() and 0 <= value <= 100000000:
                query = query.filter(**{column: value})
        except InvalidOperation:
            pass
    for key, column in {
        "breed":"approved__cow__breed", "lactation":"approved__cow__lactation",
        "condition":"approved__equipment__condition", "unit":"approved__dairy__unit",
        "product_type":"approved__dairy__product_type", "equipment_type":"approved__equipment__equipment_type",
        "brand":"approved__equipment__brand",
    }.items():
        if value := request.GET.get(key, "").strip()[:80]:
            if key=="product_type":
                query=query.filter(Q(approved__dairy__product_type__iexact=value)|Q(approved__dairy__product_code__iexact=value))
            elif key=="equipment_type":
                query=query.filter(Q(approved__equipment__equipment_type__iexact=value)|Q(approved__equipment__equipment_code__iexact=value))
            else:
                query = query.filter(**{f"{column}__iexact": value})
    from .listing_choices import AGE_BOUNDS, AGES, WORKING
    for key,lookup in (("min_age","gte"),("max_age","lte")):
        try:
            age=int(request.GET.get(key,""))
        except ValueError:
            continue
        ranges=[code for code,(low,high) in AGE_BOUNDS.items() if (high>age if lookup=="gte" else low<=age)]
        query=query.filter(Q(**{"approved__cow__age_months__"+lookup:age})|Q(approved__cow__age_months__isnull=True,approved__cow__age_range__in=ranges))
    if request.GET.get("age_range"):
        code=request.GET["age_range"]
        if code=="UNKNOWN":
            query=query.filter(approved__cow__age_months__isnull=True,approved__cow__age_range__in=["","UNKNOWN"])
        elif code in AGE_BOUNDS:
            low,high=AGE_BOUNDS[code]
            query=query.filter(Q(approved__cow__age_range=code)|Q(approved__cow__age_months__gte=low,approved__cow__age_months__lt=high))
    if request.GET.get("yield_unknown")=="1":
        query=query.filter(approved__cow__milk_yield__isnull=True)
    if request.GET.get("working_status"):
        query=query.filter(approved__equipment__working_status=request.GET["working_status"])
    if request.GET.get("delivery") == "1":
        query = query.filter(approved__delivery=True)
    nearby_requested=request.GET.get("nearby")=="1"
    profile=getattr(request.user,"profile",None) if request.user.is_authenticated and request.user.role==USER else None
    nearby_point=getattr(profile,"map_point",{}) or {}
    nearby_available=bool(nearby_point.get("lat") and nearby_point.get("lon"))
    nearby_radius=50
    if nearby_requested and nearby_available:
        from math import radians, sin, cos, asin, sqrt
        try:
            nearby_radius=int(request.GET.get("radius",50))
        except (ValueError,TypeError):
            nearby_radius=50
        nearby_radius=max(10,min(250,nearby_radius))
        origin_lat,origin_lon=map(radians,(float(nearby_point["lat"]),float(nearby_point["lon"])))
        matches=[]
        for row in query.exclude(approved__map_point={}).iterator(chunk_size=200):
            try:
                point=row.approved.approximate_point
                if not point: continue
                lat,lon=map(radians,(float(point["lat"]),float(point["lon"])))
                h=sin((lat-origin_lat)/2)**2+cos(origin_lat)*cos(lat)*sin((lon-origin_lon)/2)**2
                distance=12742*asin(sqrt(max(0,min(1,h))))
                if distance<=nearby_radius: matches.append(row.pk)
            except (ValueError,KeyError,TypeError):
                continue
        query=query.filter(pk__in=matches)
    sort = request.GET.get("sort")
    if sort == "relevance" and search:
        query = query.annotate(relevance=forms_relevance(search)).order_by("-relevance","-created_at","-pk")
    else:
        query = query.order_by({"low":"approved__price","high":"-approved__price"}.get(sort,"-created_at"), "-pk")
    district_scope = public_listings(include_reserved=True).filter(approved__state=state) if state else public_listings(include_reserved=True)
    page = page_for(request, query)
    return render(request, "market/catalog.html", {"title":title, "category":category, "slug":slug,"nearby_requested":nearby_requested,"nearby_available":nearby_available,"nearby_radius":nearby_radius,
        "age_ranges":AGES,"working_statuses":WORKING,"lactations":[("",_("Any"))]+[(v,l) for v,l in DETAIL_FORMS[Category.COW].base_fields["lactation"].choices if v], "categories":categories(), "page":page, "states":STATE_CHOICES,
        "map_listings":[{"point":row.approved.approximate_point,"title":row.approved.title,
                         "url":reverse("listing_detail",args=[row.pk])} for row in page if row.approved.approximate_point],
        "districts":district_scope.order_by("approved__district").values_list("approved__district",flat=True).distinct(),
        "breeds":list(DETAIL_FORMS[Category.COW].base_fields["breed"].choices)[1:],
        "units":list(DETAIL_FORMS[Category.DAIRY].base_fields["unit"].choices)[1:],
        "conditions":[(value,label) for value,label in DETAIL_FORMS[Category.EQUIPMENT].base_fields["condition"].choices if value]})


def forms_relevance(term):
    from django.db.models import Case as ExpressionCase, Value, When
    return ExpressionCase(
        When(approved__title__iexact=term, then=Value(3)),
        When(approved__title__icontains=term, then=Value(2)),
        When(approved__description__icontains=term, then=Value(1)), default=Value(0),
    )


PRIVATE_FIELDS = {"id","revision","tag","serial","licence","licence_required","welfare","pin"}


def revision_fields(revision, private=False):
    from .listing_presentation import fields
    return fields(revision, private)


def listing_detail(request, pk):
    svc.release_due_reservations(pk)
    listing = get_object_or_404(public_listings(include_reserved=True), pk=pk)
    user = request.user
    ratings = listing.ratings.filter(published=True).order_by("-created_at")
    return render(request, "market/listing_detail.html", {"listing":listing,"revision":listing.approved,
        "fields":revision_fields(listing.approved), "owner":user.is_authenticated and user.pk == listing.seller_id,
        "favorite":user.is_authenticated and Favorite.objects.filter(buyer=user,listing=listing).exists(),
        "ratings":page_for(request, ratings, 8), "rating_avg":ratings.aggregate(avg=Avg("stars"))["avg"]})


def info(request, slug):
    pages = {
        "about": (_("About Pashudhan"), _("Pashudhan connects buyers and sellers of cows, cow-milk products and farm equipment across India. Listing reviewers check submissions before publication.")),
        "help": (_("Help centre"), _("Use Buyer mode to shop and Seller mode to manage listings. A single account holds your orders, sales and messages.")),
        "contact": (_("Contact and support"), _("Sign in to send a support request. You can also check the status of your existing requests from your account.")),
        "terms": (_("Terms of use"), _("Sellers are responsible for truthful listings and lawful trade. Buyers and sellers must independently confirm eligibility, required documents and lawful fulfilment before completing transactions.")),
        "privacy": (_("Privacy policy"), _("Account data is used for marketplace operations and safety. Supporting evidence is private and available only to authorized people. Account closure revokes access and retains transaction records for resolution and applicable retention duties.")),
        "policies": (_("Marketplace policies"), _("Cow listings are limited to female cows and heifers. The marketplace prohibits slaughter-related sales and expired dairy products. Reviewer approval does not certify veterinary health, food safety or transport eligibility.")),
    }
    if slug not in pages:
        raise Http404
    title, content = pages[slug]
    return render(request, "market/info.html", {"title": title, "content":content, "slug":slug})


@allowed(USER, mode="BUYER")
def buyer_dashboard(request):
    return render(request, "market/buyer.html", {"cart_count":request.user.cart_lines.count(),
        "favorites_count":request.user.favorites.count(), "order_count":request.user.purchases.count(), "request_count":request.user.cow_buys.count(), "orders":request.user.purchases.order_by("-created_at")[:6],
        "requests":request.user.cow_buys.select_related("revision").order_by("-created_at")[:6],
        "active_orders":request.user.purchases.filter(state__in=[Order.State.PENDING,Order.State.CONFIRMED,Order.State.PREPARING,Order.State.READY,Order.State.DISPATCHED]).count(),
        "active_offers":request.user.cow_buys.filter(state__in=[CowRequest.State.OPEN,CowRequest.State.COUNTERED,CowRequest.State.AGREED,CowRequest.State.RESERVED,CowRequest.State.PURCHASE]).count(),
        "unread_messages":Message.objects.filter(Q(thread__buyer=request.user)|Q(thread__seller=request.user),read_at__isnull=True).exclude(sender=request.user).count(),
        "upcoming_inspections":request.user.cow_buys.filter(state__in=svc.COW_INSPECTION,inspection_accepted=True,inspection_at__gte=timezone.now()).select_related("revision").order_by("inspection_at")[:5],
        "recent_listings":public_listings().exclude(seller=request.user).order_by("-created_at")[:4], "categories":categories()})


@allowed(USER, mode="SELLER")
def seller_dashboard(request):
    user = request.user
    listings = user.listings.select_related("current","inventory").order_by("-created_at")
    choice = request.GET.get("listings")
    filtered = listings
    if choice == "pending":
        filtered = listings.filter(state__in=[Listing.State.SUBMITTED, Listing.State.IN_REVIEW])
    elif choice == Listing.State.REJECTED:
        filtered = listings.filter(state__in=[Listing.State.REJECTED, Listing.State.CHANGES])
    elif choice in Listing.State.values:
        filtered = listings.filter(state=choice)
    return render(request,"market/seller.html",{"listings":page_for(request,filtered,12 if choice else 5), "categories":categories(),
        "drafts":user.listing_drafts.filter(deleted=False,submitted=None), "seller":getattr(user,"seller",None), "total":listings.count(),
        "published":listings.filter(state=Listing.State.PUBLISHED).count(),
        "pending_count":listings.filter(state__in=[Listing.State.SUBMITTED, Listing.State.IN_REVIEW]).count(),
        "offer_count":user.cow_sales.filter(state=CowRequest.State.OPEN).count(),
        "pending_orders":user.sales.filter(state=Order.State.PENDING).count(),
        "completed_count":user.sales.filter(state=Order.State.COMPLETED).count()+user.cow_sales.filter(state=CowRequest.State.COMPLETED).count(),
        "listing_filters": [ ("all", _("All listings")), ("pending", _("Pending")), ("PUBLISHED", _("Approved")), ("REJECTED", _("Needs attention")), ("RESERVED", _("Reserved")), ("SOLD", _("Sold")), ("ARCHIVED", _("Archived")), ("WITHDRAWN", _("Withdrawn")) ],
        "revenue":user.sales.filter(state=Order.State.COMPLETED).aggregate(total=Sum("total"))["total"] or 0,
        "orders":user.sales.order_by("-created_at")[:5],
        "requests":user.cow_sales.select_related("revision").order_by("-created_at")[:5],
        "upcoming_inspections":user.cow_sales.filter(state__in=svc.COW_INSPECTION,inspection_accepted=True,inspection_at__gte=timezone.now()).select_related("revision").order_by("inspection_at")[:5]})


@seller_only
@rate_limit("seller-verification", 8, 600)
def verification(request):
    seller = getattr(request.user,"seller",None)
    if seller and seller.state == SellerVerification.State.SUSPENDED:
        raise PermissionDenied(_("Contact support about suspended seller verification."))
    form = SellerEvidenceForm(request.POST or None,request.FILES or None,
                              initial={"business_name":seller.business_name} if seller else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            seller, _created = SellerVerification.objects.update_or_create(user=request.user,
                defaults={**form.cleaned_data,"state":SellerVerification.State.PENDING,"notes":"",
                          "decided_at":None,"decided_by":None})
            svc.audit(request.user,"seller_verification_requested",seller)
            for admin in User.objects.filter(role=ADMIN):
                svc.notice(admin,"seller_verification_requested",str(seller.pk),"admin_sellers")
        messages.success(request,_("Verification submitted for review."))
        return redirect("seller_dashboard")
    return form_page(request,_("Seller verification"),form,_("Submit evidence"),seller=seller)


def profile_location(user):
    profile = getattr(user, "profile", None)
    point = getattr(profile, "map_point", {}) or {}
    return {**{name:getattr(profile,name,"") for name in ("state","district","locality")},
            "map_pin":getattr(profile,"pin",""), "pickup_address":getattr(profile,"address",""),
            "map_latitude":point.get("lat",""), "map_longitude":point.get("lon","")}


def listing_saved_addresses(user):
    return [{"id":a.pk,"label":a.label,"locality":a.locality,"state":a.state,"district":a.district,
             "map_pin":a.pin,"pickup_address":a.line,"map_latitude":a.map_point.get("lat",""),
             "map_longitude":a.map_point.get("lon","")} for a in user.addresses.filter(active=True).order_by("-updated_at")]


def remember_listing_location(user, data):
    from config.locations import coordinates
    profile = getattr(user,"profile",None)
    if not profile:
        return
    state,district,locality = (data.get(n,"").strip() for n in ("state","district","locality"))
    if state not in dict(STATE_CHOICES) or not district or not locality or len(district)>60 or len(locality)>90:
        return
    try:
        point=coordinates(data.get("map_latitude"),data.get("map_longitude"))
    except forms.ValidationError:
        return
    pin=data.get("map_pin","")
    if pin and (len(pin)!=6 or not pin.isascii() or not pin.isdigit() or pin.startswith("0")):
        return
    profile.state,profile.district,profile.locality=state,district,locality
    profile.map_point=point
    profile.pin=pin
    profile.address=data.get("pickup_address","")[:160]
    profile.save(update_fields=["state","district","locality","map_point","pin","address","updated_at"])


def listing_editor(request, category, listing=None, assisted=False):
    from . import drafts
    from .models import ListingDraft
    if category not in Category.values:
        raise Http404
    source = listing.current if listing else None
    token = request.POST.get("draft_id") or request.GET.get("draft")
    if token:
        try:
            draft = get_object_or_404(ListingDraft,pk=token,owner=request.user,category=category,deleted=False)
        except (ValueError, forms.ValidationError):
            raise Http404
        if draft.listing_id != (listing.pk if listing else None):
            raise Http404
    else:
        draft = drafts.start(request.user,category,source,request.LANGUAGE_CODE)
    if draft.submitted_id:
        return redirect("listing_preview",draft.submitted_id)
    if draft.source_id != (source.pk if source else None):
        return conflict(request,_("This listing changed. Open a fresh working copy before submitting."),"seller_dashboard")
    if request.method == "POST" and request.POST.get("delete") == "1":
        draft.deleted=True
        draft.save(update_fields=["deleted"])
        return redirect("reviewer_dashboard" if assisted else "seller_dashboard")
    errors=[]
    if request.method == "POST":
        draft,errors=drafts.save(draft,request.POST,request.FILES)
    data=drafts.form_data(draft)
    if request.method == "POST" and not assisted and request.POST.get("remember_location") == "1" and not errors:
        remember_listing_location(request.user,data)
    initial={key:data.getlist(key) if len(data.getlist(key))>1 else data.get(key) for key in data}
    bound=request.method=="POST" and request.POST.get("draft") != "1"
    base=ListingForm(data if bound else None,category=category,source=source,draft=draft,initial=initial,map_initial={"lat":data.get("map_latitude",""),"lon":data.get("map_longitude","")})
    instance=None
    if source:
        old=getattr(source,DETAIL_ACCESSORS[category])
        instance=type(old)(**{f.name:getattr(old,f.name) for f in old._meta.concrete_fields if not f.primary_key and f.name!="revision"})
    detail=DETAIL_FORMS[category](data if bound else None,instance=instance,initial=initial)
    assist=AssistedSellerForm(data if bound else None,prefix="assist",initial={"seller":data.get("assist-seller",""),"consent":data.get("assist-consent","")}) if assisted else None
    preview=None
    status=200
    if bound:
        if request.POST.get("preview")=="1":
            base.fields["consent"].required=False
        valid=base.is_valid() & detail.is_valid()
        if assist:
            valid=assist.is_valid() and valid
        for message in errors:
            base.add_error(None,message)
        if valid and not errors:
            seller=request.user
            consent=""
            if assist:
                seller=User.objects.filter(email=assist.cleaned_data["seller"].casefold(),role=USER,is_active=True).first()
                consent=assist.cleaned_data["consent"]
                if not seller or not email_is_eligible(seller):
                    assist.add_error("seller",_("Choose an eligible seller account."))
                    seller=None
            if seller:
                draft.seller=seller
                draft.save(update_fields=["seller"])
                from .listing_content import generate
                revision=base.save(commit=False)
                revision.content_language=draft.language
                preview_title,preview_description=generate(revision,detail.instance,category)
                if source and not source.generated_content and not base.cleaned_data.get("regenerate"):
                    preview_title,preview_description=source.title,source.description
                preview={"title":preview_title,"description":preview_description,"price":revision.price,"location":", ".join([revision.locality,revision.district,revision.state]),"unit":detail.instance.selling_unit if category=="DAIRY" else ""}
                if request.POST.get("submit")=="1":
                    try:
                        with transaction.atomic():
                            locked=ListingDraft.objects.select_for_update().get(pk=draft.pk)
                            if locked.submitted_id:
                                return redirect("listing_preview",locked.submitted_id)
                            result=svc.create_revision(request.user,seller,category,base,detail,listing,consent,submit=True)
                            locked.submitted=result
                            locked.save(update_fields=["submitted"])
                    except svc.Conflict as error:
                        base.add_error(None,str(error))
                        status=409
                    else:
                        messages.success(request,_("Your listing has been sent for review."))
                        return redirect("listing_preview",result.pk)
    elif request.method=="POST":
        for message in errors:
            messages.error(request,message)
        messages.success(request,_("Draft saved. You can continue later."))
        return redirect(request.path+"?draft="+str(draft.pk))
    return render(request,"market/listing_form.html",{
        "title":_("Edit listing") if listing else _("Create listing"),"form":base,"details":detail,"assist":assist,
        "category":Category(category).label,"category_code":category,"draft":draft,"draft_version":draft.updated_at.isoformat(),"preview":preview,
        "saved_location":profile_location(request.user) if not assisted else {}, "saved_addresses":listing_saved_addresses(request.user) if not assisted else [], "remember_location":data.get("remember_location")=="1", "location_fields":[base[name] for name in ("state","district","locality","map_pin","pickup_address","pickup_landmark")], "sections":listing_sections(base,detail,category),"optional_fields":[detail[n] for n in detail.optional],
        "source":source,"listing":listing,"listing_states":STATE_OPTIONS[1:],
        "existing_photos":zip(base.existing_photos,base["remove_photos"]),
        "feedback":source.reviews.exclude(decision="").order_by("-decided_at").first() if source else None,
    },status=status)


@allowed(USER, REVIEWER)
def draft_image(request, pk):
    from .models import DraftPhoto
    photo=get_object_or_404(DraftPhoto.objects.select_related("draft"),pk=pk,draft__owner=request.user,draft__deleted=False)
    response=FileResponse(photo.file.open("rb"),content_type="image/jpeg")
    response["Cache-Control"]="private, no-store"
    return response


@require_POST
@allowed(USER, REVIEWER, verified=True)
@rate_limit("draft-autosave", 120, 60)
def listing_autosave(request, pk):
    from .models import ListingDraft
    if request.user.role == USER and request.session.get("market_mode","BUYER") != "SELLER":
        raise PermissionDenied
    with transaction.atomic():
        locked=get_object_or_404(ListingDraft.objects.select_for_update(),pk=pk,owner=request.user,deleted=False,submitted=None)
        if locked.listing_id and (locked.listing.current_id != locked.source_id or locked.listing.state in {Listing.State.RESERVED,Listing.State.SOLD,Listing.State.SUSPENDED,Listing.State.ARCHIVED}):
            return JsonResponse({"error":"conflict"},status=409)
        if request.POST.get("version") != locked.updated_at.isoformat():
            return JsonResponse({"error":"conflict"},status=409)
        exclude={"csrfmiddlewaretoken","draft","submit","preview","delete","draft_id","autosave","version","photos"}
        locked.data={key:request.POST.getlist(key) for key in request.POST if key not in exclude and not key.startswith(("remove_","assign_","photo_"))}
        try: locked.step=min(4,max(1,int(request.POST.get("step",1))))
        except ValueError: locked.step=1
        locked.save(update_fields=["data","step","updated_at"])
    return JsonResponse({"version":locked.updated_at.isoformat()})


@seller_only
@rate_limit("listing-upload", 20, 600)
def listing_new(request, category):
    return listing_editor(request,category.upper())


@seller_only
@rate_limit("listing-upload", 20, 600)
def listing_edit(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("current","inventory"), pk=pk,seller=request.user)
    if listing.state in {Listing.State.RESERVED,Listing.State.SOLD,Listing.State.SUSPENDED,Listing.State.ARCHIVED}:
        raise PermissionDenied
    return listing_editor(request,listing.category,listing)


@reviewer_only
@rate_limit("listing-upload", 20, 600)
def assisted_listing(request, category):
    return listing_editor(request,category.upper(),assisted=True)


def can_read_revision(user, revision):
    if not user.is_authenticated:
        return False
    return user.role == ADMIN or revision.listing.seller_id == user.pk or (
        user.role == REVIEWER and (revision.author_id == user.pk or revision.reviews.filter(assignee=user).exists())
    )


@allowed()
def listing_preview(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("current","seller","inventory"),pk=pk)
    revision = listing.current
    if not revision or not can_read_revision(request.user,revision):
        raise Http404
    if request.GET.get("revision"):
        revision = get_object_or_404(listing.revisions,version=request.GET["revision"]) if request.GET["revision"].isdigit() else None
        if not revision or not can_read_revision(request.user,revision):
            raise Http404
    return render(request,"market/listing_detail.html",{"listing":listing,"revision":revision,"private":True,
        "owner":listing.seller_id==request.user.pk,"fields":revision_fields(revision,True),
        "current_preview":revision.pk == listing.current_id, "can_submit":svc.eligible_seller(listing.seller),
        "revisions":listing.revisions.all() if request.user.role != REVIEWER else [], "decisions":revision.reviews.exclude(decision="")})


@require_POST
@seller_only
def listing_submit(request, pk):
    listing = get_object_or_404(Listing,pk=pk,seller=request.user)
    try:
        svc.submit_listing(listing,request.user)
    except svc.Conflict as error:
        return conflict(request,error,"listing_preview",pk)
    messages.success(request,_("Listing submitted for review."))
    return redirect("listing_preview",pk)


@seller_only
def listing_appeal(request, pk):
    listing = get_object_or_404(Listing,pk=pk,seller=request.user)
    return reason_action(request,_("Appeal review decision"),lambda reason:svc.appeal_listing(listing,request.user,reason),
                         "listing_preview",pk)


@require_POST
@seller_only
@transaction.atomic
def listing_withdraw(request,pk):
    listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk, seller=request.user)
    if listing.state in {Listing.State.RESERVED,Listing.State.SOLD,Listing.State.SUSPENDED,Listing.State.ARCHIVED}:
        return conflict(request,_("This listing cannot be withdrawn."),"listing_preview",pk)
    listing.state = Listing.State.WITHDRAWN
    listing.save(update_fields=["state","updated_at"])
    svc.audit(request.user,"listing_withdrawn",listing)
    messages.success(request,_("Listing withdrawn."))
    return redirect("seller_dashboard")


@seller_only
def stock(request,pk):
    listing = get_object_or_404(Listing.objects.select_related("inventory"),pk=pk,seller=request.user)
    class StockForm(forms.Form):
        quantity = forms.IntegerField(label=_("Total stock including reserved units"),min_value=0,max_value=100000)
        collection_date = forms.DateField(label=_("Collection date"),required=False,widget=forms.DateInput(attrs={"type":"date"}))
        availability_confirmed = forms.BooleanField(label=_("I confirm this milk is available today. Availability ends within the configured marketplace window, no later than midnight. This is not a food-safety expiry."),required=False)
    form = StockForm(request.POST or None,initial={"quantity":listing.inventory.on_hand})
    if listing.category != Category.DAIRY or listing.approved.dairy.product_code != "MILK":
        form.fields.pop("collection_date")
        form.fields.pop("availability_confirmed")
    if request.method == "POST" and form.is_valid():
        try:
            svc.set_stock(listing,request.user,form.cleaned_data["quantity"],form.cleaned_data.get("collection_date"),form.cleaned_data.get("availability_confirmed",False))
        except svc.Conflict as error:
            form.add_error(None,str(error))
        else:
            messages.success(request,_("Stock updated."))
            return redirect("listing_preview",pk)
    return form_page(request,_("Manage inventory"),form,_("Save stock"))


def listing_image(request,pk):
    photo = get_object_or_404(ListingImage.objects.select_related("revision__listing"),pk=pk)
    public = public_listings(include_reserved=True).filter(pk=photo.revision.listing_id,approved_id=photo.revision_id).exists()
    user = request.user
    preview = (
        user.is_authenticated and user.role == REVIEWER and email_is_eligible(user)
        and photo.position == 0 and user.pk != photo.revision.author_id
        and photo.revision.listing.current_id == photo.revision_id
        and photo.revision.listing.state == Listing.State.SUBMITTED
        and photo.revision.reviews.filter(decision="", assignee__isnull=True).exists()
    )
    if not public and not preview and not can_read_revision(user, photo.revision):
        raise Http404
    if not photo.file.storage.exists(photo.file.name):
        raise Http404
    content_type = "image/jpeg" if photo.file.name.lower().endswith((".jpg", ".jpeg")) else "image/webp"
    response = FileResponse(photo.file.open("rb"), content_type=content_type)
    response["Cache-Control"] = "public, max-age=0, must-revalidate" if public else "private, no-store"
    return response


@allowed()
def private_file(request, kind, pk):
    if kind == "seller":
        row = get_object_or_404(SellerVerification,pk=pk)
        if request.user.role != ADMIN and row.user_id != request.user.pk:
            raise Http404
        file = row.evidence
    elif kind == "listing":
        row = get_object_or_404(Evidence.objects.select_related("revision__listing"),pk=pk)
        if not can_read_revision(request.user,row.revision):
            raise Http404
        file = row.file
    else:
        raise Http404
    if not file or not file.storage.exists(file.name):
        raise Http404
    svc.audit(request.user,"document_downloaded",row)
    is_photo = kind == "listing" and row.kind == Evidence.Kind.MEDICAL
    response = FileResponse(file.open("rb"),content_type="image/webp" if is_photo else "application/pdf",
                            as_attachment=True,filename="medical-record.webp" if is_photo else "evidence.pdf")
    response["Cache-Control"] = "private, no-store"
    return response


@reviewer_only
def reviewer_dashboard(request):
    tasks = Review.objects.filter(decision="", revision__listing__state__in=[Listing.State.SUBMITTED,Listing.State.IN_REVIEW],
                                  revision__listing__current_id=F("revision_id")).filter(Q(assignee=None)|Q(assignee=request.user))
    tasks = tasks.exclude(revision__author=request.user)
    queue_count=tasks.count()
    assigned_count=tasks.filter(assignee=request.user).count()
    term=request.GET.get("q", "").strip()[:100]
    if term:
        tasks=tasks.filter(Q(revision__title__icontains=term)|Q(revision__district__icontains=term)|Q(revision__listing__seller__email__icontains=term))
    if request.GET.get("category") in Category.values:
        tasks = tasks.filter(revision__listing__category=request.GET["category"])
    if request.GET.get("assigned") == "1":
        tasks = tasks.filter(assignee=request.user)
    if request.GET.get("older") == "1":
        tasks = tasks.filter(created_at__lte=timezone.now()-timedelta(days=3))
    tasks = tasks.exclude(revision__author=request.user).select_related(
        "revision__listing__seller", "assignee",
    ).prefetch_related("revision__images").order_by("created_at")
    history = reviewer_decisions(request.user)
    return render(request, "market/reviewer.html", {
        "drafts":request.user.listing_drafts.filter(submitted=None,deleted=False), "tasks": page_for(request, tasks), "history": history[:12],
        "queue_count":queue_count,"assigned_count":assigned_count,"correction_count":history.filter(decision=Review.Decision.CHANGES).count(), "decision_count": history.count(), "approved_count": history.filter(decision=Review.Decision.APPROVED).count(),
        "categories": categories(),
        "assisted": Listing.objects.filter(current__author=request.user).select_related("current").order_by("-updated_at")[:8],
    })


def reviewer_decisions(user):
    return Review.objects.filter(assignee=user).exclude(decision="").select_related(
        "revision__listing__seller",
    ).order_by("-decided_at", "-pk")


@reviewer_only
def review_history(request):
    history = reviewer_decisions(request.user)
    if request.GET.get("decision") in Review.Decision.values:
        history = history.filter(decision=request.GET["decision"])
    return render(request, "market/review_history.html", {"history": page_for(request, history)})


@reviewer_only
def review_detail(request,pk):
    review = get_object_or_404(Review.objects.select_related("revision__listing__seller","assignee"),pk=pk)
    if (review.assignee_id not in {None, request.user.pk}
        or (review.decision and review.assignee_id != request.user.pk)
        or (not review.decision and (review.revision.listing.current_id != review.revision_id
            or review.revision.listing.state not in {Listing.State.SUBMITTED, Listing.State.IN_REVIEW}))):
        raise Http404
    listing = review.revision.listing
    form = DecisionForm(request.POST or None)
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            svc.decide_review(review,request.user,form.cleaned_data)
        except svc.Conflict as error:
            form.add_error(None,str(error))
            status = 409
        else:
            messages.success(request,_("Review decision saved."))
            return redirect("reviewer_dashboard")
    previous=listing.revisions.filter(version__lt=review.revision.version).order_by("-version").first() if review.assignee_id==request.user.pk else None
    changes=[]
    if previous:
        before=dict(revision_fields(previous,True))
        for label,value in revision_fields(review.revision,True):
            if before.get(label)!=value:
                changes.append((label,before.get(label,_("Not specified")),value))
    return render(request,"market/review.html",{"review":review,"listing":listing,"revision":review.revision,
        "changes":changes,"fields":revision_fields(review.revision, review.assignee_id==request.user.pk),"form":form,
        "previous":listing.revisions.filter(version__lt=review.revision.version).order_by("-version").first() if review.assignee_id==request.user.pk else None},status=status)


@require_POST
@reviewer_only
def review_claim(request,pk):
    review = get_object_or_404(Review,pk=pk)
    try:
        svc.assign_review(review,request.user,request.user)
    except svc.Conflict as error:
        return conflict(request,error,"reviewer_dashboard")
    return redirect("review_detail",pk)


@require_POST
@reviewer_only
def assisted_submit(request,pk):
    row = get_object_or_404(Listing,current__author=request.user,pk=pk)
    try:
        svc.submit_listing(row,request.user)
    except svc.Conflict as error:
        return conflict(request,error,"reviewer_dashboard")
    return redirect("reviewer_dashboard")


def conflict(request,error,route,*args):
    return render(request,"market/error.html",{"title":_("Action unavailable"),"content":str(error),
                                             "back":reverse(route,args=args),
                                             "language_next":reverse(route,args=args)},status=409)


def reason_action(request,title,callback,route,*args):
    form = ReasonForm(request.POST or None)
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            result = callback(form.cleaned_data["reason"])
        except svc.Conflict as error:
            status = 409
            form.add_error(None,str(error))
        else:
            messages.success(request,_("Your request was recorded."))
            return redirect(route,*args) if route else redirect("case_detail",result.pk)
    return render(request,"accounts/form.html",{"title":title,"form":form,"button":_("Submit")},status=status)


@buyer_only
def favorites(request):
    return render(request,"market/results.html",{"title":_("Favourites"),
        "page":page_for(request,public_listings(include_reserved=True).filter(favorite__buyer=request.user).order_by("-created_at"))})


@require_POST
@buyer_only
def favorite_toggle(request,pk):
    listing = get_object_or_404(public_listings(include_reserved=True),pk=pk)
    item, created = Favorite.objects.get_or_create(buyer=request.user,listing=listing)
    if not created:
        item.delete()
    return redirect("listing_detail",pk)


@buyer_only
def compare(request):
    ids = request.session.get("comparison",[])
    rows = list(public_listings(include_reserved=True).filter(category=Category.COW,pk__in=ids))
    return render(request,"market/compare.html",{"rows":sorted(rows,key=lambda item:ids.index(item.pk))})


@require_POST
@buyer_only
def compare_change(request,pk):
    ids = request.session.get("comparison",[])
    if pk in ids:
        ids.remove(pk)
    else:
        get_object_or_404(public_listings(include_reserved=True),pk=pk,category=Category.COW)
        if len(ids) >= 3:
            return conflict(request,_("Compare up to three cows."),"compare")
        ids.append(pk)
    request.session["comparison"] = ids
    return redirect("compare")


def cart_display(user, listing_id=None):
    scope=CartItem.objects.filter(buyer=user)
    if listing_id is not None:
        scope=scope.filter(listing_id=listing_id)
    lines = list(scope.select_related("revision","listing","listing__approved")
                 .order_by("created_at"))
    for item in lines:
        item.line_total = item.revision.price * item.quantity
        item.changed = item.revision_id != item.listing.approved_id
    return lines


@buyer_only
def cart(request):
    lines = cart_display(request.user)
    return render(request,"market/cart.html",{"lines":lines,"total":sum(row.line_total for row in lines)})


@require_POST
@buyer_only
def cart_change(request,pk):
    if request.POST.get("remove") == "1":
        CartItem.objects.filter(buyer=request.user,listing_id=pk).delete()
    else:
        form = QuantityForm(request.POST)
        if not form.is_valid():
            return render(request,"accounts/form.html",{"title":_("Update cart"),"form":form,"button":_("Update cart")},status=422)
        try:
            svc.set_cart(request.user,pk,form.cleaned_data["quantity"])
        except svc.Conflict as error:
            return conflict(request,error,"cart")
    return redirect(reverse("checkout",query={"listing":pk}) if request.POST.get("buy_now") == "1" else "cart")


@buyer_only
def checkout(request):
    profile=getattr(request.user,"profile",None)
    address=", ".join(dict.fromkeys(filter(None,[getattr(profile,n,"") for n in ("address","locality","district","state","pin")])))[:350]
    saved = request.user.addresses.filter(active=True).order_by("-updated_at").first()
    form = CheckoutForm(request.POST or None,initial={"key":uuid.uuid4(),"saved_address":saved.pk if saved else None,"address":address,"state":getattr(profile,"state",""),"district":getattr(profile,"district","")},user=request.user,map_initial=getattr(profile,"map_point",{}))
    selected = request.POST.get("listing") if request.method == "POST" else request.GET.get("listing")
    if selected and (not selected.isdigit() or len(selected)>18):
        raise Http404
    lines = cart_display(request.user, int(selected) if selected else None)
    if request.method != "POST" and lines:
        choices = [(code,label) for code,label in Order.Fulfilment.choices if all((line.revision.delivery if code=="DELIVERY" else line.revision.pickup_available) for line in lines)]
        form.fields["fulfilment"].choices=choices
        if len(choices)==1: form.initial["fulfilment"]=choices[0][0]
    status = 200
    if request.method == "POST" and form.is_valid():
        form.cleaned_data["listing_id"] = int(selected) if selected else None
        try:
            rows = svc.place_orders(request.user,form.cleaned_data)
        except svc.Conflict as error:
            status = 409
            form.add_error(None,str(error))
        else:
            messages.success(request,_("Orders placed."))
            return redirect("order_detail",rows[0].pk) if len(rows)==1 else redirect("buyer_orders")
    fees = {}
    for item in lines:
        seller_id = item.listing.seller_id
        fees[seller_id] = max(fees.get(seller_id,0),item.revision.delivery_fee)
    total = sum(row.line_total for row in lines)
    return render(request,"market/checkout.html",{"form":form,"lines":lines,"total":total,
        "delivery_total":total+sum(fees.values()),"fee":sum(fees.values()),
        "selected_listing":selected, "delivery_available":all(row.revision.delivery for row in lines),
        "pickup_available":all(row.revision.pickup_available for row in lines)},status=status)


@allowed(USER,mode="BUYER")
def buyer_orders(request):
    return list_orders(request,False)


@allowed(USER,mode="SELLER")
def seller_orders(request):
    return list_orders(request,True)


def history_filter(request, queryset, active_states):
    choice = request.GET.get("status", "all")
    counts = {"all": queryset.count(), "active": queryset.filter(state__in=active_states).count(),
              "completed": queryset.filter(state="COMPLETED").count(),
              "closed": queryset.exclude(state__in=[*active_states, "COMPLETED"]).count()}
    if choice not in counts:
        choice = "all"
    if choice == "active":
        queryset = queryset.filter(state__in=active_states)
    elif choice == "completed":
        queryset = queryset.filter(state="COMPLETED")
    elif choice == "closed":
        queryset = queryset.exclude(state__in=[*active_states, "COMPLETED"])
    tabs = [(key, label, counts[key]) for key, label in (("all", _("All")), ("active", _("Active")), ("completed", _("Completed")), ("closed", _("Closed / disputed")))]
    return queryset, choice, tabs


def list_orders(request,sales):
    queryset, choice, tabs = history_filter(request, request.user.sales if sales else request.user.purchases,
        [Order.State.PENDING, Order.State.CONFIRMED, Order.State.PREPARING, Order.State.READY, Order.State.DISPATCHED])
    return render(request,"market/history.html",{"title":_("Sales orders") if sales else _("Purchase orders"),
        "orders":page_for(request,queryset.order_by("-created_at")), "history_kind":"order", "sales":sales,
        "history_status":choice,"history_tabs":tabs})


@allowed(USER,mode="BUYER")
def buyer_cows(request):
    return list_cows(request,False)


@allowed(USER,mode="SELLER")
def seller_cows(request):
    return list_cows(request,True)


def list_cows(request,sales):
    queryset, choice, tabs = history_filter(request, request.user.cow_sales if sales else request.user.cow_buys,
        [CowRequest.State.OPEN, CowRequest.State.COUNTERED, CowRequest.State.AGREED, CowRequest.State.RESERVED, CowRequest.State.PURCHASE])
    return render(request,"market/history.html",{"title":_("Incoming cow requests") if sales else _("My cow requests"),
        "cow_rows":page_for(request,queryset.select_related("revision").order_by("-created_at")),
        "history_kind":"cow", "sales":sales, "history_status":choice,"history_tabs":tabs})


def access_transaction(request,model,pk,write=False):
    row = get_object_or_404(model,pk=pk)
    if request.user.role == ADMIN and not write:
        return row,False
    buyer = row.buyer_id == request.user.pk
    if request.user.role != USER or (not buyer and row.seller_id != request.user.pk):
        raise Http404
    if write:
        if not email_is_eligible(request.user):
            raise PermissionDenied(_("Verify your email to continue."))
        if request.session.get("market_mode","BUYER") != ("BUYER" if buyer else "SELLER"):
            raise PermissionDenied(_("Switch to the matching marketplace mode to continue."))
    return row,buyer


@allowed(USER,ADMIN)
def order_detail(request,pk):
    row, buyer = access_transaction(request,Order,pk)
    active_side = request.user.role == USER and request.session.get("market_mode","BUYER") == ("BUYER" if buyer else "SELLER")
    pickup_visible = not buyer or row.state in {"CONFIRMED","PREPARING","READY","COMPLETED"}
    return render(request,"market/order.html",{"order":row,"buyer_side":buyer,"active_side":active_side,
                                               "pickup_visible":pickup_visible,"fulfilment_form":FulfilmentForm(initial={"at":row.fulfilment_at,"note":row.fulfilment_note})})


@allowed(USER,verified=True)
def order_transition(request,pk,action):
    row, _buyer_side = access_transaction(request,Order,pk,True)
    if action in {"cancel","reject"}:
        return reason_action(request,_("Cancel or reject order"),lambda reason:svc.order_action(row,request.user,action,reason),
                             "order_detail",pk)
    if request.method != "POST":
        from django.http import HttpResponseNotAllowed
        return HttpResponseNotAllowed(["POST"])
    if action not in {"confirm","prepare","fulfil","complete","payment_report","payment_confirm","schedule"}:
        raise Http404
    try:
        if action == "schedule":
            form = FulfilmentForm(request.POST)
            if not form.is_valid():
                messages.error(request, _("Enter a valid date and delivery or pickup instructions."))
                return redirect("order_detail",pk)
            svc.order_action(row,request.user,action,data=form.cleaned_data)
        else:
            svc.order_action(row,request.user,action,request.POST.get("pickup_instructions", ""))
    except svc.Conflict as error:
        return render(request,"market/order.html",{"order":row,"buyer_side":_buyer_side,"active_side":True,"pickup_visible":not _buyer_side or row.state in {"CONFIRMED","PREPARING","READY","COMPLETED"},"fulfilment_form":FulfilmentForm(initial={"at":row.fulfilment_at,"note":row.fulfilment_note}),"action_error":str(error)},status=409)
    return redirect("order_detail",pk)


@buyer_only
def cow_new(request,pk):
    svc.release_due_reservations(pk)
    listing = get_object_or_404(public_listings(),pk=pk,category=Category.COW)
    if listing.seller_id == request.user.pk:
        raise PermissionDenied
    profile=getattr(request.user,"profile",None)
    location=", ".join(dict.fromkeys(filter(None,[getattr(profile,n,"") for n in ("locality","district","state")])))[:100]
    form = CowRequestForm(request.POST or None,initial={"amount":listing.approved.price,"location":location},map_initial=getattr(profile,"map_point",{}))
    status=200
    if request.method == "POST" and form.is_valid():
        try:
            row = svc.create_cow_request(request.user,pk,form.cleaned_data)
        except svc.Conflict as error:
            status = 409
            form.add_error(None,str(error))
        else:
            return redirect("cow_detail",row.pk)
    return render(request,"accounts/form.html",{"title":_("Request a cow inspection or purchase"),
        "form":form,"button":_("Send request")},status=status)


def cow_context(request, row, buyer, **forms_override):
    active_side = request.user.role == USER and request.session.get("market_mode","BUYER") == ("BUYER" if buyer else "SELLER")
    now = timezone.now()
    terminal = row.state in svc.COW_TERMINAL | {CowRequest.State.DISPUTED}
    inspection_stage = row.state in svc.COW_INSPECTION
    purchase_stage = row.state == CowRequest.State.PURCHASE
    place = ", ".join(filter(None,[row.revision.pickup_address,row.revision.pickup_landmark]))
    # Buyer must not receive the private farm address until the seller shares it.
    if buyer:
        place = row.inspection_place or ""
    inspection_form = InspectionForm(initial={"place":row.inspection_place or place}, map_initial=row.inspection_map_point or ({} if buyer else row.revision.map_point))
    transport_form = TransportForm(initial={"place":row.transport_place or place,"method":row.transport_method or ("PICKUP" if row.revision.pickup_available else "DELIVERY"),"fee":row.transport_fee},map_initial=row.transport_map_point)
    transport_form.fields["method"].choices = [(code,label) for code,label in transport_form.fields["method"].choices if (code=="PICKUP" and row.revision.pickup_available) or (code=="DELIVERY" and row.revision.delivery)]
    context = {"row":row,"buyer_side":buyer,"active_side":active_side,"terminal":terminal,"inspection_stage":inspection_stage,"purchase_stage":purchase_stage,
        "inspection_future":bool(inspection_stage and row.inspection_accepted and row.inspection_at and row.inspection_at>now),
        "inspection_waiting_other":bool(inspection_stage and row.inspection_accepted and (row.buyer_inspected if buyer else row.seller_inspected) and not (row.seller_inspected if buyer else row.buyer_inspected)),
        "purchase_waiting_other":bool(inspection_stage and (row.buyer_agreed if buyer else row.seller_agreed) and not (row.seller_agreed if buyer else row.buyer_agreed)),
        "transport_future":bool(purchase_stage and row.transport_accepted and row.transport_at and row.transport_at>now),
        "can_negotiate":row.state in svc.COW_NEGOTIATION and (not row.expires_at or row.expires_at>now) and ((buyer and row.state=="COUNTERED") or (not buyer and row.state=="OPEN")),
        "can_accept_inspection":bool(inspection_stage and row.inspection_at and row.inspection_at>now and row.inspection_proposer_id and row.inspection_proposer_id!=request.user.pk and not row.inspection_accepted),
        "can_record_inspection":bool(inspection_stage and row.inspection_accepted and row.inspection_at and row.inspection_at<=now and not (row.buyer_inspected if buyer else row.seller_inspected)),
        "can_purchase":inspection_stage and row.buyer_inspected and row.seller_inspected and not (row.buyer_agreed if buyer else row.seller_agreed),
        "can_accept_transport":bool(purchase_stage and not row.transport_accepted and row.transport_at and row.transport_at>now and row.transport_proposer_id and row.transport_proposer_id!=request.user.pk),
        "can_handover":bool(purchase_stage and row.transport_accepted and row.payment_acknowledged and row.transport_at and row.transport_at<=now and not (row.buyer_confirmed if buyer else row.seller_confirmed)),
        "can_cancel":not terminal and not (row.payment_reported or row.buyer_confirmed or row.seller_confirmed),
        "offer_form":OfferForm(initial={"amount":row.amount}),"inspection_form":inspection_form,"reservation_form":ReservationForm(initial={"until":row.reservation_requested_until or now+timedelta(days=3)}),"transport_form":transport_form}
    context["activity"] = AuditEvent.objects.filter(entity="CowRequest",entity_id=row.pk).order_by("-created_at")[:20]
    context.update(forms_override)
    return context


@allowed(USER,ADMIN)
def cow_detail(request,pk):
    row,buyer = access_transaction(request,CowRequest,pk)
    if row.state == "RESERVED" and row.reservation_until and row.reservation_until <= timezone.now():
        try:
            svc.cow_action(row,None,"expire",{})
        except svc.Conflict:
            pass
        row.refresh_from_db()
    return render(request,"market/cow_request.html",cow_context(request,row,buyer))


@allowed(USER,verified=True)
def cow_transition(request,pk,action):
    row,buyer = access_transaction(request,CowRequest,pk,True)
    svc.release_due_reservations(row.listing_id)
    row.refresh_from_db()
    if action in {"cancel","decline"}:
        return reason_action(request,_("Cancel or decline request"),
            lambda reason:svc.cow_action(row,request.user,action,{"reason":reason}),"cow_detail",pk)
    if request.method != "POST":
        from django.http import HttpResponseNotAllowed
        return HttpResponseNotAllowed(["POST"])
    allowed_actions = {"counter","inspect","accept","reserve","request_reservation","decline_reservation","release","inspection_accept","inspection_decline","inspected","purchase","transport","transport_accept","payment_report","payment_confirm","handover"}
    if action not in allowed_actions:
        raise Http404
    form_info = {"counter":(OfferForm,"offer_form"),"inspect":(InspectionForm,"inspection_form"),"reserve":(ReservationForm,"reservation_form"),"request_reservation":(ReservationForm,"reservation_form"),"transport":(TransportForm,"transport_form")}.get(action)
    form = form_info[0](request.POST) if form_info else None
    if form is not None and not form.is_valid():
        return render(request,"market/cow_request.html",cow_context(request,row,buyer,**{form_info[1]:form}),status=422)
    if action == "handover" and request.POST.get("acknowledge") != "yes":
        return render(request,"market/cow_request.html",cow_context(request,row,buyer,action_error=_("Confirm lawful handover and documentation.")),status=409)
    try:
        svc.cow_action(row,request.user,action,form.cleaned_data if form else {})
    except svc.Conflict as error:
        row.refresh_from_db()
        return render(request,"market/cow_request.html",cow_context(request,row,buyer,action_error=str(error),**({form_info[1]:form} if form else {})),status=409)
    messages.success(request,_("Transaction updated."))
    return redirect("cow_detail",pk)


@buyer_only
def rating_new(request,kind,pk):
    filters = {}
    if kind == "product":
        source = get_object_or_404(OrderItem.objects.select_related("order","listing"),pk=pk,
                                    order__buyer=request.user,order__state=Order.State.COMPLETED)
        filters["order_item"] = source
    elif kind == "cow":
        source = get_object_or_404(CowRequest,pk=pk,buyer=request.user,state=CowRequest.State.COMPLETED)
        filters["cow_request"] = source
    else:
        raise Http404
    form = RatingForm(request.POST or None)
    status = 200
    if Rating.objects.filter(**filters).exists():
        return conflict(request,_("A rating was already submitted for this transaction."),"buyer_dashboard")
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                rating = Rating.objects.create(author=request.user,listing=source.listing,
                                                **filters,**form.cleaned_data)
                svc.audit(request.user,"rating_submitted",rating)
        except IntegrityError:
            return conflict(request,_("A rating was already submitted for this transaction."),"buyer_dashboard")
        messages.success(request,_("Rating submitted for moderation."))
        return redirect("buyer_dashboard")
    return render(request,"accounts/form.html",{"title":_("Rate your purchase"),"form":form,"button":_("Submit rating")},status=status)


@require_POST
@buyer_only
def start_conversation(request,pk):
    listing = get_object_or_404(public_listings(include_reserved=True),pk=pk)
    if listing.seller_id == request.user.pk:
        raise PermissionDenied
    thread,_created = Conversation.objects.get_or_create(listing=listing,buyer=request.user,seller=listing.seller)
    return redirect("conversation",thread.pk)


@require_POST
@allowed(USER,verified=True)
def transaction_conversation(request,kind,pk):
    if kind not in {"order","cow"}:
        raise Http404
    row,_buyer = access_transaction(request,Order if kind=="order" else CowRequest,pk,True)
    listing = row.lines.first().listing if kind=="order" else row.listing
    thread,_created = Conversation.objects.get_or_create(listing=listing,buyer=row.buyer,seller=row.seller)
    return redirect("conversation",thread.pk)


@allowed(USER)
def inbox(request):
    rows = Conversation.objects.filter(Q(buyer=request.user)|Q(seller=request.user))
    return render(request,"market/inbox.html",{"threads":page_for(request,rows.select_related(
        "listing__current","buyer","seller").order_by("-updated_at"))})


@allowed(USER)
@rate_limit("chat",35,60)
def conversation(request,pk):
    thread = get_object_or_404(Conversation.objects.filter(Q(buyer=request.user)|Q(seller=request.user))
        .select_related("listing__current","buyer","seller"),pk=pk)
    other = thread.seller if thread.buyer_id==request.user.pk else thread.buyer
    form = MessageForm(request.POST or None)
    if request.method=="POST":
        if not email_is_eligible(request.user) or not other.is_active:
            raise PermissionDenied
        if request.POST.get("seen")=="1":
            thread.messages.exclude(sender=request.user).filter(read_at__isnull=True).update(read_at=timezone.now())
            return redirect("conversation",pk)
        if form.is_valid():
            with transaction.atomic():
                Message.objects.create(thread=thread,sender=request.user,body=form.cleaned_data["body"])
                thread.save(update_fields=["updated_at"])
                svc.notice(other,"message_received",thread.listing.current.title,"conversation",thread.pk)
            return redirect("conversation",pk)
    return render(request,"market/conversation.html",{"thread":thread,"other":other,"form":form,
        "notes":page_for(request,thread.messages.select_related("sender").order_by("-pk"),25)})


NOTICE_LABELS = {
    "seller_verification_requested":lambda: _("Seller verification requested"),
    "seller_verification_updated":lambda: _("Seller verification updated"),
    "listing_submitted":lambda: _("Listing submitted for review"),
    "listing_approved":lambda: _("Listing approved"),
    "listing_changes":lambda: _("Changes requested on listing"),
    "listing_rejected":lambda: _("Listing rejected"),
    "listing_appealed":lambda: _("Listing review appealed"),
    "listing_expired":lambda: _("Listing expired"),
    "listing_moderated":lambda: _("Listing moderation status updated"),
    "new_assignment":lambda: _("New review assignment"),
    "order_placed":lambda: _("New order"),
    "order_update":lambda: _("Order updated"),
    "payment_update":lambda: _("Payment status updated"),
    "cow_request_created":lambda: _("New cow purchase request"),
    "cow_request_update":lambda: _("Cow purchase request updated"),
    "case_opened":lambda: _("New support or dispute case"),
    "case_update":lambda: _("Case status updated"),
    "message_received":lambda: _("New message"),
}


@allowed()
def notifications(request):
    page = page_for(request,request.user.notices.order_by("-pk"),20)
    for row in page:
        row.event_label = NOTICE_LABELS.get(row.event,lambda: _("Marketplace update"))()
    return render(request,"market/notices.html",{"page":page})


@require_GET
@never_cache
@allowed()
def notices_unread(request):
    unread = request.user.notices.filter(read_at__isnull=True).count()
    return JsonResponse({"user": request.user.pk, "unread": unread})


@require_POST
@allowed()
def notices_read(request):
    rows = request.user.notices.filter(read_at__isnull=True)
    if request.POST.get("id","").isdigit():
        rows = rows.filter(pk=request.POST["id"])
    rows.update(read_at=timezone.now())
    return redirect("notifications")


@allowed(USER,REVIEWER,verified=True)
@rate_limit("support",12,600)
def report(request,kind,pk=None):
    actor = request.user
    if kind == "listing":
        listing = public_listings(include_reserved=True).filter(pk=pk).first()
        if not listing and actor.role==REVIEWER:
            listing = Listing.objects.filter(pk=pk,current__reviews__assignee=actor).first()
        if not listing:
            raise Http404
        handler = lambda reason: svc.open_case(actor,reason,listing=listing,kind=Case.Kind.REPORT)
    elif kind == "user":
        target = get_object_or_404(User,pk=pk,role=USER)
        if not Conversation.objects.filter(Q(buyer=actor,seller=target)|Q(seller=actor,buyer=target)).exists():
            raise Http404
        def handler(reason):
            with transaction.atomic():
                row = svc.open_case(actor,reason,kind=Case.Kind.REPORT)
                row.reported_user=target
                row.save(update_fields=["reported_user"])
                return row
    elif kind in {"order","cow"}:
        row,_buyer_side = access_transaction(request,Order if kind=="order" else CowRequest,pk,True)
        handler = lambda reason: svc.open_case(actor,reason,kind=Case.Kind.DISPUTE,**{kind:row})
    elif kind=="support" and pk is None:
        handler = lambda reason:svc.open_case(actor,reason)
    else:
        raise Http404
    return reason_action(request,_("Open a support or dispute case"),handler,None)


@allowed()
def cases(request):
    return render(request,"market/cases.html",{"page":page_for(request,request.user.cases.order_by("-created_at"))})


@allowed()
def case_detail(request,pk):
    qs = Case.objects.select_related("filed_by","order","cow_request","listing","reported_user")
    row = get_object_or_404(qs if request.user.role==ADMIN else qs.filter(filed_by=request.user),pk=pk)
    form = ReasonForm(request.POST or None)
    status=200
    if request.method == "POST":
        if request.user.role!=ADMIN:
            raise PermissionDenied
        if request.POST.get("action") not in {"review","resolve","cancel","dismiss"}:
            return HttpResponseBadRequest()
        if form.is_valid():
            try:
                svc.resolve_case(row,request.user,form.cleaned_data["reason"],request.POST["action"])
            except svc.Conflict as error:
                form.add_error(None,str(error))
                status=409
            else:
                return redirect("case_detail",pk)
    return render(request,"market/case_detail.html",{"case":row,"form":form,"admin_view":request.user.role==ADMIN},status=status)


@admin_only
def admin_dashboard(request):
    listings = Listing.objects.filter(demo=False).select_related("seller", "current")
    pending = listings.filter(state__in=[Listing.State.SUBMITTED, Listing.State.IN_REVIEW]).order_by("updated_at")
    stats = [
        (_("Accounts"), User.objects.count(), "user"),
        (_("Pending seller verification"), SellerVerification.objects.filter(state="PENDING").count(), "shield"),
        (_("Live listings"), public_listings().count(), "leaf"),
        (_("Awaiting review"), pending.count(), "check"),
        (_("Inquiries"), Conversation.objects.count(), "chat"),
    ]
    return render(request, "market/admin.html", {
        "stats": stats, "pending": pending[:8], "listings": listings.order_by("-created_at")[:8],
        "accounts": User.objects.order_by("-date_joined")[:8],
        "events": AuditEvent.objects.select_related("actor").order_by("-pk")[:10],
    })


@admin_only
def admin_users(request):
    rows = User.objects.select_related("profile").order_by("-date_joined")
    if term:=request.GET.get("q","").strip()[:100]:
        rows=rows.filter(Q(email__icontains=term)|Q(first_name__icontains=term)|Q(last_name__icontains=term))
    if request.GET.get("role") in User.Role.values:
        rows=rows.filter(role=request.GET["role"])
    if request.GET.get("active") in {"yes","no"}:
        rows=rows.filter(is_active=request.GET["active"]=="yes")
    return render(request,"market/admin_users.html",{"page":page_for(request,rows),"roles":User.Role.choices})


@admin_only
def admin_user(request,pk):
    user=get_object_or_404(User.objects.select_related("profile"),pk=pk)
    return render(request,"market/admin_user.html",{"account":user,
        "activity":AuditEvent.objects.filter(actor=user).order_by("-pk")[:15],
        "activity_orders":Order.objects.filter(Q(buyer=user)|Q(seller=user)).order_by("-pk")[:12],
        "activity_requests":CowRequest.objects.filter(Q(buyer=user)|Q(seller=user)).select_related("revision").order_by("-pk")[:12],
        "reviews":Review.objects.filter(assignee=user).exclude(decision="").select_related("revision").order_by("-pk")[:15]})


@require_POST
@admin_only
@transaction.atomic
def admin_account_action(request,pk,action):
    user=get_object_or_404(User,pk=pk)
    if user.role==ADMIN:
        raise PermissionDenied
    if action=="activate" and not user.closed_at:
        user.is_active=True
    elif action=="suspend":
        user.is_active=False
        svc.hold_for_account_change(request.user,user)
    elif action=="revoke" and user.role==REVIEWER:
        user.role=USER
        AuditEvent.objects.create(actor=request.user,action="reviewer_revoked",entity="User",entity_id=user.pk)
    else:
        raise Http404
    if action in {"suspend","revoke"}:
        tasks=Review.objects.filter(assignee=user,decision="")
        Listing.objects.filter(current__reviews__in=tasks,state=Listing.State.IN_REVIEW).update(state=Listing.State.SUBMITTED)
        tasks.update(assignee=None)
    user.session_version+=1
    user.save(update_fields=["role","is_active","session_version"])
    svc.audit(request.user,f"account_{action}",user)
    messages.success(request,_("Account updated."))
    return redirect("admin_user",pk)


@admin_only
@rate_limit("reviewer-invites",12,600)
def admin_invite(request):
    class InviteForm(forms.Form):
        email=forms.EmailField(label=_("Reviewer email"))
        confirm=forms.BooleanField(label=_("I authorize this reviewer appointment"))
    form=InviteForm(request.POST or None)
    if request.method=="POST" and form.is_valid():
        email=form.cleaned_data["email"].strip().casefold()
        user=User.objects.filter(email=email).first()
        if user and (user.role!=USER or not user.is_active):
            form.add_error("email",_("Choose a new email or an eligible marketplace account."))
        else:
            with transaction.atomic():
                AccountToken.objects.filter(email=email,purpose="INVITE",used_at__isnull=True).update(used_at=timezone.now())
                raw=issue_token(AccountToken.Purpose.INVITE,email,user=user,issuer=request.user,hours=24)
                token=AccountToken.objects.filter(email=email,purpose="INVITE").latest("pk")
                svc.audit(request.user,"reviewer_invited",token)
            token_email(request,_("Pashudhan reviewer invitation"),"accept_invite",raw,email)
            messages.success(request,_("A reviewer invitation was created."))
            return redirect("admin_users")
    return form_page(request,_("Appoint Listing Reviewer"),form,_("Create invitation"))


@admin_only
def admin_sellers(request):
    rows=SellerVerification.objects.select_related("user").order_by("-updated_at")
    return render(request,"market/admin_sellers.html",{"page":page_for(request,rows)})


@admin_only
def admin_seller(request,pk):
    row=get_object_or_404(SellerVerification.objects.select_related("user"),pk=pk)
    class SellerDecision(forms.Form):
        state=forms.ChoiceField(label=_("Verification decision"),choices=SellerVerification.State)
        notes=forms.CharField(label=_("Decision notes"),max_length=1000,widget=forms.Textarea(attrs={"rows":4}))
    form=SellerDecision(request.POST or None,initial={"state":row.state,"notes":row.notes})
    if request.method=="POST" and form.is_valid():
        with transaction.atomic():
            row.state=form.cleaned_data["state"]
            row.notes=form.cleaned_data["notes"]
            row.decided_by=request.user
            row.decided_at=timezone.now()
            row.save()
            svc.audit(request.user,"seller_verification_updated",row,row.state)
            svc.notice(row.user,"seller_verification_updated",row.get_state_display(),"seller_dashboard")
        return redirect("admin_sellers")
    return form_page(request,_("Seller verification decision"),form,_("Save decision"),seller=row)


@admin_only
def admin_reviews(request):
    rows=Review.objects.filter(decision="",revision__listing__current_id=F("revision_id"),
        revision__listing__state__in=[Listing.State.SUBMITTED,Listing.State.IN_REVIEW]
    ).select_related("revision__listing","assignee").order_by("created_at")
    return render(request,"market/admin_reviews.html",{"page":page_for(request,rows),
        "reviewers":User.objects.filter(role=REVIEWER,is_active=True)})


@require_POST
@admin_only
def admin_assign(request,pk):
    row=get_object_or_404(Review,pk=pk)
    reviewer_id=request.POST.get("reviewer","")
    if not reviewer_id.isdigit():
        return HttpResponseBadRequest()
    reviewer=get_object_or_404(User,pk=reviewer_id,role=REVIEWER,is_active=True)
    try:
        with transaction.atomic():
            svc.assign_review(row,reviewer,request.user)
            svc.notice(reviewer,"new_assignment",row.revision.title,"review_detail",row.pk)
    except svc.Conflict as error:
        return conflict(request,error,"admin_reviews")
    return redirect("admin_reviews")


@admin_only
def admin_listings(request):
    rows=Listing.objects.select_related("current","seller").order_by("-pk")
    if request.GET.get("state") in Listing.State.values:
        rows=rows.filter(state=request.GET["state"])
    if request.GET.get("category") in Category.values:
        rows = rows.filter(category=request.GET["category"])
    return render(request, "market/admin_listings.html", {
        "page": page_for(request, rows), "states": Listing.State.choices, "categories": categories(),
    })


@admin_only
def admin_listing_action(request,pk,action="suspend"):
    listing=get_object_or_404(Listing,pk=pk)
    def change(reason):
        with transaction.atomic():
            row=Listing.objects.select_for_update().get(pk=listing.pk)
            if row.state==Listing.State.SOLD:
                raise svc.Conflict(_("A sold listing is part of transaction history."))
            targets = {"suspend":Listing.State.SUSPENDED,"archive":Listing.State.ARCHIVED,"restore":Listing.State.WITHDRAWN}
            if action not in targets or (action=="restore" and row.state!=Listing.State.SUSPENDED):
                raise Http404
            if action in {"suspend","archive"}:
                for order in Order.objects.filter(lines__listing=row).distinct().exclude(state__in=svc.ORDER_TERMINAL|{Order.State.DISPUTED}):
                    svc.open_case(request.user,reason,order=order,kind=Case.Kind.DISPUTE)
                for cow in row.cow_requests.exclude(state__in=svc.COW_TERMINAL|{CowRequest.State.DISPUTED}):
                    svc.open_case(request.user,reason,cow=cow,kind=Case.Kind.DISPUTE)
            row.state=targets[action]
            row.moderation_reason=reason
            row.save(update_fields=["state","moderation_reason","updated_at"])
            svc.audit(request.user,f"listing_{action}",row)
            row.current.reviews.filter(decision="").update(assignee=None)
            svc.notice(row.seller,"listing_moderated",row.current.title,"listing_preview",row.pk)
    titles={"suspend":_("Suspend listing"),"archive":_("Archive listing"),"restore":_("Allow seller to resubmit")}
    if action not in titles:
        raise Http404
    return reason_action(request,titles[action],change,"listing_preview",pk)


@admin_only
def admin_transactions(request,kind):
    if kind == "inquiries":
        rows = Conversation.objects.select_related("buyer", "seller", "listing__current").order_by("-updated_at")
        return render(request, "market/admin_inquiries.html", {"page": page_for(request, rows)})
    if kind=="orders":
        rows, choice, tabs = history_filter(request, Order.objects.all(), [Order.State.PENDING, Order.State.CONFIRMED, Order.State.PREPARING, Order.State.READY, Order.State.DISPATCHED])
        return render(request,"market/history.html",{"title":_("All orders"), "history_kind":"order", "history_status":choice, "history_tabs":tabs,
            "orders":page_for(request,rows.order_by("-pk"))})
    if kind=="requests":
        rows, choice, tabs = history_filter(request, CowRequest.objects.all(), [CowRequest.State.OPEN, CowRequest.State.COUNTERED, CowRequest.State.AGREED, CowRequest.State.RESERVED, CowRequest.State.PURCHASE])
        return render(request,"market/history.html",{"title":_("All cow requests"), "history_kind":"cow", "history_status":choice, "history_tabs":tabs,
            "cow_rows":page_for(request,rows.select_related("revision").order_by("-pk"))})
    raise Http404


@admin_only
def admin_cases(request):
    rows=Case.objects.select_related("filed_by").order_by("-pk")
    if request.GET.get("state") in Case.State.values:
        rows=rows.filter(state=request.GET["state"])
    return render(request,"market/cases.html",{"page":page_for(request,rows),"staff":True,"states":Case.State.choices})


@admin_only
def admin_audit(request):
    return render(request,"market/admin_audit.html",{"page":page_for(request,AuditEvent.objects.select_related("actor").order_by("-pk"),25)})


@require_POST
@admin_only
@transaction.atomic
def admin_export(request,kind):
    def safe(value):
        result=str(value)
        return "'"+result if result.startswith(("=","+","-","@","\t","\r")) else result
    if kind=="orders":
        headings=["id","buyer_id","seller_id","state","total","created"]
        rows=Order.objects.order_by("pk").values_list("pk","buyer_id","seller_id","state","total","created_at")
    elif kind=="listings":
        headings=["id","seller_id","category","state","title","created"]
        rows=Listing.objects.order_by("pk").values_list("pk","seller_id","category","state","current__title","created_at")
    else:
        raise Http404
    response=HttpResponse(content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition":f'attachment; filename="pashudhan-{kind}.csv"',"Cache-Control":"no-store"})
    writer=csv.writer(response)
    writer.writerow(headings)
    for row in rows.iterator():
        writer.writerow(map(safe,row))
    svc.audit(request.user,f"csv_export_{kind}",request.user)
    return response


@admin_only
def admin_settings(request):
    class SettingsForm(forms.Form):
        listing_days=forms.IntegerField(label=_("Listing duration (days)"),min_value=1,max_value=365)
        order_hours=forms.IntegerField(label=_("Order acceptance window (hours)"),min_value=1,max_value=168)
        request_hours=forms.IntegerField(label=_("Cow request window (hours)"),min_value=1,max_value=336)
        reservation_hours=forms.IntegerField(label=_("Cow reservation window (hours)"),min_value=1,max_value=336)
    initial={name:SiteSetting.number(name,default) for name,default in
             {"listing_days":90,"order_hours":48,"request_hours":96,"reservation_hours":72}.items()}
    form=SettingsForm(request.POST or None,initial=initial)
    if request.method=="POST" and form.is_valid():
        with transaction.atomic():
            for key,value in form.cleaned_data.items():
                row,_created=SiteSetting.objects.update_or_create(pk=key,defaults={"value":value})
            svc.audit(request.user,"site_settings_saved",request.user)
        messages.success(request,_("Settings saved."))
        return redirect("admin_settings")
    return form_page(request,_("Platform settings"),form,_("Save settings"))


@admin_only
def admin_master(request):
    class MasterForm(forms.Form):
        group=forms.ChoiceField(label=_("Reference group"),choices=[
            ("district",_("Districts")),("equipment",_("Equipment types")),("dairy",_("Dairy product types"))])
        label=forms.CharField(label=_("Reference label"),max_length=100)
        active=forms.BooleanField(label=_("Active"),required=False,initial=True)
    form=MasterForm(request.POST or None)
    if request.method=="POST" and form.is_valid():
        with transaction.atomic():
            row,_created=MasterData.objects.update_or_create(group=form.cleaned_data["group"],
                label=form.cleaned_data["label"],defaults={"active":form.cleaned_data["active"]})
            svc.audit(request.user,"reference_saved",row)
        return redirect("admin_master")
    return render(request,"market/admin_master.html",{"form":form,"page":page_for(request,MasterData.objects.order_by("group","label"))})


@admin_only
def admin_ratings(request):
    return render(request,"market/admin_ratings.html",{"page":page_for(request,
        Rating.objects.select_related("listing__current","author").order_by("-pk"))})


@require_POST
@admin_only
@transaction.atomic
def admin_rating_action(request,pk):
    row=get_object_or_404(Rating,pk=pk)
    if request.POST.get("action") not in {"publish","hide"}:
        return HttpResponseBadRequest()
    row.published=request.POST["action"]=="publish"
    row.save(update_fields=["published","updated_at"])
    svc.audit(request.user,"rating_moderated",row,str(row.published))
    return redirect("admin_ratings")


def health(request):
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status":"ok"})


@rate_limit("search-suggestions",60,60)
def search_suggestions(request):
    term=request.GET.get("q","").strip()[:80]
    rows=public_listings(include_reserved=True).filter(Q(approved__title__icontains=term)|Q(approved__cow__breed__icontains=term)|Q(approved__locality__icontains=term)|Q(approved__district__icontains=term)|Q(approved__equipment__brand__icontains=term)|Q(approved__dairy__product_type__icontains=term)).order_by("-created_at")[:6] if len(term)>=2 else []
    return JsonResponse({"results":[{"title":row.approved.title,"url":reverse("listing_detail",args=[row.pk])} for row in rows]})


def seller_store(request,pk):
    seller = get_object_or_404(SellerVerification.objects.select_related("user"),
        user_id=pk,user__is_active=True,user__role=USER,state="VERIFIED")
    if not email_is_eligible(seller.user):
        raise Http404
    listings = public_listings(include_reserved=True).filter(seller=seller.user).order_by("-created_at")
    ratings = Rating.objects.filter(listing__seller=seller.user,published=True).select_related("listing__current").order_by("-pk")
    summary = ratings.aggregate(average=Avg("stars"),count=Count("pk"))
    return render(request,"market/seller_store.html",{"seller":seller,"page":page_for(request,listings),
        "reviews":ratings[:8],"summary":summary})
