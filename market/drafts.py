"""Private working copies, independent of published revisions."""
import hashlib
from django.db import transaction
from django.forms.models import model_to_dict
from django.http import QueryDict
from django.utils.translation import gettext as _
from .models import ListingDraft, DraftPhoto
from .listing_choices import PHOTO_LIMITS, REQUIRED_ANGLES


def form_data(draft):
    data = QueryDict(mutable=True)
    for key, values in draft.data.items():
        data.setlist(key, values if isinstance(values, list) else [values])
    return data


def photo_errors(draft, submission=False):
    photos = list(draft.images.all())
    errors = []
    limit = PHOTO_LIMITS[draft.category]
    legacy_names=set(draft.source.images.values_list("file",flat=True)) if draft.source_id else set()
    legacy_count = draft.source.images.count() if draft.source_id else 0
    if len(photos) > limit and not (draft.category != "COW" and len(photos) <= legacy_count and all(p.file.name in legacy_names for p in photos)):
        errors.append(_("Keep at most %(count)s photographs.") % {"count":limit})
    if draft.category == "COW":
        angles = [p.angle for p in photos]
        if any(angles.count(angle)>1 for angle in REQUIRED_ANGLES):
            errors.append(_("Assign each required angle only once."))
        if submission:
            for angle in sorted(REQUIRED_ANGLES-set(angles)):
                errors.append(_("Please add the %(angle)s view.") % {"angle":_(angle.title())})
            if any(not p.angle for p in photos):
                errors.append(_("Assign or remove unlabelled photographs before submitting."))
        hashes = []
        for photo in photos:
            with photo.file.open("rb") as file:
                hashes.append(hashlib.sha256(file.read()).hexdigest())
        if len(hashes) != len(set(hashes)):
            errors.append(_("This photo is already used. Choose a different photograph for each view."))
    elif submission and not photos:
        errors.append(_("Please add a product photograph."))
    return errors


@transaction.atomic
def start(owner, category, source=None, language="en"):
    # Serialize creation and reuse the one active working copy for this editor.
    from accounts.models import User
    User.objects.select_for_update().get(pk=owner.pk)
    draft = ListingDraft.objects.filter(owner=owner, category=category, source=source, submitted=None, deleted=False).first()
    if draft:
        return draft
    data = {}
    if source:
        detail = getattr(source, {"COW":"cow","DAIRY":"dairy","EQUIPMENT":"equipment"}[category])
        for obj in (source, detail):
            for key,value in model_to_dict(obj).items():
                if value is not None and key not in ("id","listing","revision","author"):
                    data[key] = value if isinstance(value,list) else str(value)
        data["quantity"] = str(source.proposed_quantity or source.listing.inventory.on_hand)
        data["fulfilment"] = "BOTH" if source.delivery and source.pickup_available else "DELIVERY" if source.delivery else "PICKUP"
        data["vaccinated"] = "" if detail.__dict__.get("vaccinated") is None else "yes" if detail.vaccinated else "no"
        data["map_latitude"] = source.map_point.get("lat", "")
        data["map_longitude"] = source.map_point.get("lon", "")
        data.pop("consent",None)
    else:
        profile = getattr(owner,"profile",None)
        data = {name: str(getattr(profile,name,"")) for name in ("state","district","locality")} if owner.role == "USER" else {}
        if profile and owner.role == "USER":
            data.update(map_pin=profile.pin,pickup_address=profile.address,map_latitude=profile.map_point.get("lat",""),map_longitude=profile.map_point.get("lon",""))
        data.update(quantity="1",net_quantity="1",unit="L",fulfilment="PICKUP",packaged="False")
    draft = ListingDraft.objects.create(owner=owner, seller=source.listing.seller if source else owner if owner.role=="USER" else None, category=category, source=source, listing=source.listing if source else None, data=data, language=source.content_language if source else language)
    if source:
        extras = 0
        for image in source.images.all():
            slot = image.angle
            if slot in ("EXTRA", "EXTRA1", "EXTRA2"):
                extras += 1
                slot = "EXTRA"+str(extras)
            photo = DraftPhoto.objects.create(draft=draft, file=image.file.name, uploader=image.uploader, angle="EXTRA" if slot.startswith("EXTRA") else slot, slot=slot, position=image.position,content_hash=image.content_hash)
            if image.position == 0:
                draft.data["cover"] = str(photo.pk)
        for photo in draft.images.all():
            if not photo.content_hash:
                with photo.file.open("rb") as content:
                    photo.content_hash=hashlib.sha256(content.read()).hexdigest()
                photo.save(update_fields=["content_hash"])
        draft.save(update_fields=["data"])
    return draft


@transaction.atomic
def save(draft, post, files):
    from .forms import normalized_photo
    from django.core.exceptions import ValidationError
    draft = ListingDraft.objects.select_for_update().get(pk=draft.pk)
    if draft.submitted_id or draft.deleted:
        return draft, []
    errors = []
    excluded = {"csrfmiddlewaretoken","draft","submit","preview","delete","draft_id"}
    draft.data = {key:post.getlist(key) for key in post if key not in excluded and not key.startswith(("remove_","assign_","photo_")) and key != "photos"}
    try:
        draft.step = min(4,max(1,int(post.get("step",1))))
    except ValueError:
        draft.step=1
    remove_ids = post.getlist("remove_photos")
    draft.images.filter(pk__in=[p.pk for p in draft.images.all() if str(p.pk) in remove_ids]).delete()
    slots = ["FRONT","LEFT","RIGHT","REAR","EXTRA1","EXTRA2"] if draft.category=="COW" else []
    assignments = [(slot, post.get("assign_"+slot)) for slot in slots if post.get("assign_"+slot)]
    ids = [pk for _,pk in assignments]
    if len(ids)!=len(set(ids)):
        errors.append(_("Do not assign the same photograph to multiple slots."))
    else:
        for slot,pk in assignments:
            photo=next((p for p in draft.images.all() if str(p.pk)==pk),None)
            if not photo:
                errors.append(_("Choose a photograph from this draft."))
                continue
            draft.images.filter(slot=slot).exclude(pk=photo.pk).update(slot="",angle="")
            photo.slot=slot
            photo.angle="EXTRA" if slot.startswith("EXTRA") else slot
            photo.save(update_fields=["slot","angle"])
    for slot in slots:
        if post.get("remove_"+slot):
            draft.images.filter(slot=slot).delete()
    uploads = [(slot,files.get("photo_"+slot)) for slot in slots] if slots else [("",file) for file in files.getlist("photos")]
    for slot,file in uploads:
        if not file:
            continue
        try:
            normalized=normalized_photo(file)
        except ValidationError as error:
            errors.extend(error.messages)
            continue
        # Validate before replacing; failed uploads never remove the retained photo.
        digest=hashlib.sha256(normalized.read()).hexdigest()
        normalized.seek(0)
        others=draft.images.exclude(slot=slot) if slot else draft.images.all()
        if draft.category=="COW" and others.filter(content_hash=digest).exists():
            errors.append(_("This photo is already used. Choose a different photograph for each view."))
            continue
        if others.count() >= PHOTO_LIMITS[draft.category]:
            errors.append(_("Remove a photograph before adding another."))
            continue
        old=draft.images.filter(slot=slot).first() if slot else None
        photo=DraftPhoto.objects.create(draft=draft,file=normalized,uploader=draft.owner,slot=slot,angle="EXTRA" if slot.startswith("EXTRA") else slot,position=old.position if old else draft.images.count(),content_hash=digest)
        cover=post.get("cover","")
        if old:
            if cover==str(old.pk):
                draft.data["cover"] = str(photo.pk)
            old.delete()
    draft.save()
    return draft, errors + photo_errors(draft)


def cleanup_unused_uploads():
    """Only orphan temporary files, never files referenced by any revision."""
    from datetime import timedelta
    from django.core.files.storage import default_storage
    from django.utils import timezone
    from .models import ListingImage
    cutoff=timezone.now()-timedelta(days=30)
    DraftPhoto.objects.filter(draft__deleted=True,draft__updated_at__lt=cutoff).delete()
    retained=set(DraftPhoto.objects.values_list("file",flat=True)) | set(ListingImage.objects.values_list("file",flat=True))
    if not default_storage.exists("drafts"):
        return
    _,names=default_storage.listdir("drafts")
    for name in names:
        if "/" in name or "\\" in name:
            continue
        path="drafts/"+name
        if path not in retained and default_storage.get_modified_time(path)<cutoff:
            default_storage.delete(path)
