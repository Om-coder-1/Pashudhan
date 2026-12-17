from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO, StringIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import close_old_connections, connection
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfWriter

from accounts.models import SellerVerification, User
from accounts.tests import account
from . import services as svc
from .models import CartItem, Case, Category, CowRequest, Evidence, Listing, Message, Notice, Order, Rating, Review, public_listings


def picture(color):
    data = BytesIO()
    Image.new("RGB",(80,80),color).save(data,"PNG")
    return SimpleUploadedFile(f"{color}.png",data.getvalue(),content_type="image/png")


def document():
    data = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(200,200)
    writer.write(data)
    return SimpleUploadedFile("sample.pdf",data.getvalue(),content_type="application/pdf")


def sign_as(user, seller=False):
    client=Client()
    client.force_login(user)
    if seller:
        client.post(reverse("switch_mode"),{"mode":"SELLER"})
    return client


def listing_data(category, photos=True):
    plan = {
        "title": f"Test {category} listing", "description": "Test listing for the marketplace.",
        "consent":"on", "fulfilment":"PICKUP", "price": "1000", "state": "Maharashtra", "district": "Pune", "locality": "Baramati", "map_pin": "413102",
    }
    if photos:
        plan["photos"] = [picture("red")]
    if category == "COW":
        plan.pop("photos", None)
        if photos:
            for angle, color in zip(("FRONT", "LEFT", "RIGHT", "REAR"), ("red", "blue", "green", "yellow")):
                plan["photo_" + angle] = picture(color)
        plan.update(animal="COW",lactation="LACTATING",health_status="NONE",age_range="2TO4",breed="Gir", age_months="41", color="Brown", tag="PRIVATE-COW-TAG", milk_yield="8",
                    health="Seller declared health history.", reason="Herd reduction")
    elif category == "DAIRY":
        plan.update(product_code="GHEE",packaged="False",net_quantity="1",manufactured=timezone.localdate().isoformat(),storage_code="COOL", quantity="6", product_type="Ghee", unit="pack",
                    expiry=(timezone.localdate() + timedelta(days=6)).isoformat())
    else:
        plan.update(equipment_code="PUMP",working_status="WORKING",damage_status="NONE",quantity="4", equipment_type="Pump", brand="Sample", model_name="Pump-1", condition="NEW")
    return plan


def create_test_market(admin=None):
    """Create the minimum inventory needed for isolated buyer and seller tests."""
    admin = admin or account("operator@example.test", User.Role.ADMIN)
    people = {name: account(f"{name}@example.test") for name in ("asha", "vivek", "meera")}
    reviewer = account("reviewer@example.test", User.Role.REVIEWER)
    for seller in people.values():
        SellerVerification.objects.create(user=seller, state="VERIFIED", decided_by=admin)
    listings = [
        (Category.DAIRY, "Fresh Cow Milk", "vivek", 72, "Nashik", "Sinnar"),
        (Category.EQUIPMENT, "Stainless Steel Milk Can", "meera", 2600, "Satara", "Wai"),
        (Category.DAIRY, "Farm-fresh Cow Ghee", "asha", 640, "Satara", "Karad"),
        (Category.COW, "Gir Dairy Cow", "asha", 76000, "Pune", "Indapur"),
        (Category.COW, "Sahiwal Cow in Bikaner", "vivek", 69000, "Bikaner", "Bikaner"),
    ]
    for category, title, name, price, district, locality in listings:
        seller = people[name]
        data = listing_data(category)
        data.update(title=title, price=price, district=district, locality=locality, submit="1")
        if category != Category.COW:
            data.update(quantity=25, delivery="on",fulfilment="BOTH")
        if district == "Bikaner":
            data.update(state="Rajasthan", map_latitude="28.0", map_longitude="73.3", map_pin="334001")
        response = sign_as(seller, seller=True).post(reverse("listing_new", args=[category.lower()]), data)
        if response.status_code != 302:
            raise AssertionError(f"Could not submit test listing {title}: {response.status_code}: {response.context['form'].errors} {response.context['details'].errors}")
        listing = Listing.objects.latest("pk")
        listing.current.title=title
        listing.current.save(update_fields=["title"])
        review = listing.current.reviews.get()
        svc.assign_review(review, reviewer, admin)
        svc.decide_review(review, reviewer, {"decision":"APPROVED", "checklist":True, "photo_checks":["FRONT", "LEFT", "RIGHT", "REAR", "SAME", "CLEAR"], "notes":"Test fixture."})


class MarketTestEnvironment:
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        override = override_settings(MEDIA_ROOT=cls.temp.name,DEBUG=True)
        override.enable()
        cls.addClassCleanup(override.disable)
        super().setUpClass()

    @classmethod
    def seed(cls):
        create_test_market()

    def member(self, name):
        return User.objects.get(email=f"{name}@example.test")


class ListingTests(MarketTestEnvironment, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seller=account("seller@example.test")
        cls.reviewer=account("reviewer@example.test",User.Role.REVIEWER)
        cls.second=account("second-reviewer@example.test",User.Role.REVIEWER)
        cls.admin=account("operator@example.test",User.Role.ADMIN)
        SellerVerification.objects.create(user=cls.seller,state="VERIFIED",decided_by=cls.admin)

    def create(self,category, data=None, seller=None):
        from django.http import QueryDict
        from django.utils.datastructures import MultiValueDict
        from . import drafts
        from .forms import ListingForm, DETAIL_FORMS
        owner=seller or self.seller
        client=sign_as(owner,True)
        payload=data or listing_data(category)
        if payload.get("submit"):
            response=client.post(reverse("listing_new",args=[category.lower()]),payload)
            self.assertEqual(response.status_code,302,(response.context["form"].errors,response.context["details"].errors) if response.context else "")
            return Listing.objects.latest("pk"),client
        # A complete revision fixture exercises the legacy submit endpoint independently
        # from the new incomplete JSON draft representation.
        post=QueryDict(mutable=True);files=MultiValueDict()
        for key,value in payload.items():
            values=value if isinstance(value,list) else [value]
            if values and hasattr(values[0],"read"):files.setlist(key,values)
            else:post.setlist(key,values)
        draft=drafts.start(owner,category)
        draft,errors=drafts.save(draft,post,files)
        self.assertFalse(errors)
        base=ListingForm(drafts.form_data(draft),category=category,draft=draft)
        detail=DETAIL_FORMS[category](drafts.form_data(draft))
        self.assertTrue(base.is_valid(),base.errors);self.assertTrue(detail.is_valid(),detail.errors)
        row=svc.create_revision(owner,owner,category,base,detail,submit=False)
        draft.submitted=row;draft.save(update_fields=["submitted"])
        return row,client

    def decide(self,listing,decision,reviewer=None):
        row=Review.objects.get(revision=listing.current,decision="")
        client=sign_as(reviewer or self.reviewer)
        self.assertEqual(client.post(reverse("review_claim",args=[row.pk])).status_code,302)
        response=client.post(reverse("review_detail",args=[row.pk]),
            {"decision":decision,"notes":"Example decision.","photo_checks":["FRONT","LEFT","RIGHT","REAR","SAME","CLEAR"]})
        self.assertEqual(response.status_code,302,response.content[:500])
        listing.refresh_from_db()
        return row

    def test_all_categories_upload_submit_review_public_only(self):
        for category in Category.values:
            with self.subTest(category=category):
                data = listing_data(category)
                data.update(map_latitude="18.523456", map_longitude="73.856789",
                            pickup_address="Private farm gate", map_pin="411011")
                listing,seller=self.create(category,data=data)
                self.assertEqual(listing.current.map_point,{"lat":"18.523456","lon":"73.856789"})
                self.assertContains(seller.get(reverse("listing_edit",args=[listing.pk])),"18.523456")
                public=reverse("listing_detail",args=[listing.pk])
                photo=reverse("listing_image",args=[listing.current.images.first().pk])
                self.assertEqual(Client().get(public).status_code,404)
                self.assertEqual(Client().get(photo).status_code,404)
                self.assertEqual(seller.get(photo).status_code,200)
                self.assertEqual(seller.post(reverse("listing_submit",args=[listing.pk])).status_code,302)
                self.assertEqual(Client().get(public).status_code,404)
                self.decide(listing,"APPROVED")
                self.assertEqual(listing.state,"PUBLISHED")
                public_view = Client().get(public)
                self.assertContains(public_view,'data-latitude="18.5"')
                self.assertNotContains(public_view,"18.523456")
                self.assertNotContains(public_view,"Private farm gate")
                self.assertEqual(Client().get(photo).headers["Content-Type"],"image/jpeg")
                self.assertTrue(listing.current.frozen_at)
                self.assertTrue(Notice.objects.filter(recipient=self.seller,event="listing_approved").exists())
                if category == "COW":
                    self.assertFalse(listing.current.documents.exists())
                    self.assertNotContains(Client().get(public), "PRIVATE-COW-TAG")

    def test_cow_reference_fields_photo_limits_and_revision_photo_changes(self):
        seller=sign_as(self.seller,True)
        url=reverse("listing_new",args=["cow"])
        missing=listing_data("COW",False)
        self.assertContains(seller.post(url,{**missing,"submit":"1"}),"Please add the")
        self.assertEqual(seller.post(url,{"draft":"1"}).status_code,302)
        self.assertFalse(Listing.objects.exists())
        listing,_=self.create("COW",{**listing_data("COW"),"submit":"1"})
        previous=listing.current
        edit=reverse("listing_edit",args=[listing.pk])
        duplicate={**missing,"photo_FRONT":picture("blue"),"submit":"1"}
        self.assertContains(seller.post(edit,duplicate),"already used")
        self.assertEqual(seller.post(edit,{**missing,"photo_FRONT":picture("cyan"),"submit":"1"}).status_code,302)
        listing.refresh_from_db()
        self.assertEqual(listing.current.images.count(),4)
        self.assertEqual(previous.images.count(),4)
        self.assertEqual(listing.current.images.get(angle="LEFT").file.name,previous.images.get(angle="LEFT").file.name)

    def test_immediate_submit_and_repeat_submit_all_categories(self):
        for category in Category.values:
            with self.subTest(category=category):
                data = listing_data(category)
                data["submit"] = "1"
                listing, seller = self.create(category, data)
                self.assertEqual(listing.state, Listing.State.SUBMITTED)
                submit = reverse("listing_submit", args=[listing.pk])
                self.assertEqual(seller.post(submit).status_code, 302)
                self.assertEqual(listing.current.reviews.count(), 1)
                self.decide(listing, "APPROVED")

    def test_previously_seeded_listing_is_not_visible_or_orderable(self):
        listing, _ = self.create("DAIRY", {**listing_data("DAIRY"), "submit":"1"})
        self.decide(listing, "APPROVED")
        Listing.objects.filter(pk=listing.pk).update(demo=True)
        self.assertFalse(public_listings().filter(pk=listing.pk).exists())
        self.assertEqual(Client().get(reverse("listing_detail", args=[listing.pk])).status_code, 404)


    def test_rejection_resubmission_and_material_edits_all_categories(self):
        reviewer = sign_as(self.reviewer)
        for category in Category.values:
            with self.subTest(category=category):
                listing, seller = self.create(category, {**listing_data(category), "submit":"1"})
                public = reverse("listing_detail", args=[listing.pk])
                preview = reverse("listing_preview", args=[listing.pk])
                edit = reverse("listing_edit", args=[listing.pk])
                task = listing.current.reviews.get()
                decision = reverse("review_detail", args=[task.pk])
                self.assertEqual(reviewer.post(reverse("review_claim", args=[task.pk])).status_code, 302)
                self.assertContains(reviewer.post(decision, {"decision":"REJECTED"}), "at least 6 characters")
                self.assertEqual(reviewer.post(decision, {"decision":"REJECTED", "notes":"Clarify the listing details."}).status_code, 302)
                self.assertContains(seller.get(preview), "Clarify the listing details.")
                self.assertEqual(Client().get(public).status_code, 404)
                data = {**listing_data(category, photos=False), "submit":"1", "seller_note":f"Corrected {category} listing"}
                self.assertEqual(seller.post(edit, data).status_code, 302)
                listing.refresh_from_db()
                self.assertEqual(listing.state, Listing.State.SUBMITTED)
                self.assertEqual(listing.current.version, 2)
                self.assertEqual(listing.current.images.count(), 4 if category == "COW" else 1)
                self.decide(listing, "APPROVED")
                self.assertContains(Client().get(public), data["seller_note"])
                self.assertEqual(seller.post(edit, {**data, "seller_note":f"Changed {category} listing"}).status_code, 302)
                listing.refresh_from_db()
                self.assertEqual(listing.state, Listing.State.SUBMITTED)
                self.assertEqual(Client().get(public).status_code, 404)

    def test_revision_edited_during_review_invalidates_previous_task(self):
        listing, seller = self.create("DAIRY", {**listing_data("DAIRY"), "submit":"1"})
        task = listing.current.reviews.get()
        reviewer = sign_as(self.reviewer)
        self.assertEqual(reviewer.post(reverse("review_claim", args=[task.pk])).status_code, 302)
        self.assertEqual(seller.post(reverse("listing_edit", args=[listing.pk]), {**listing_data("DAIRY", False),"submit":"1"}).status_code, 302)
        listing.refresh_from_db()
        self.assertEqual(listing.state, Listing.State.SUBMITTED)
        self.assertNotEqual(task.revision_id, listing.current_id)
        self.assertEqual(reviewer.post(reverse("review_detail", args=[task.pk]), {"decision":"APPROVED"}).status_code, 404)

    def test_verification_and_upload_validation(self):
        user=account("unverified-seller@example.test")
        listing,client=self.create("EQUIPMENT",seller=user)
        SellerVerification.objects.create(user=user, state=SellerVerification.State.SUSPENDED)
        submit = reverse("listing_submit", args=[listing.pk])
        preview = reverse("listing_preview", args=[listing.pk])
        conflict = client.post(submit)
        self.assertContains(conflict, f'name="next" value="{preview}"', status_code=409)
        language = client.post(reverse("language"), {"language":"mr", "next":preview}, follow=True)
        self.assertEqual(language.status_code, 200)
        self.assertContains(language, '<html lang="mr">')
        client.post(reverse("language"), {"language":"en", "next":preview})
        buyer=sign_as(user)
        self.assertEqual(buyer.post(reverse("listing_submit",args=[listing.pk])).status_code,403)
        item=listing_data("COW")
        item["photo_FRONT"]=SimpleUploadedFile("file.png",b"not an image",content_type="image/png")
        response=client.post(reverse("listing_new",args=["cow"]),item)
        self.assertContains(response,"One of the images could not be read.")
        self.assertEqual(Listing.objects.count(),1)
        item=listing_data("DAIRY")
        item["expiry"]=(timezone.localdate()-timedelta(days=1)).isoformat()
        self.assertContains(client.post(reverse("listing_new",args=["dairy"]),item),
                            "Enter a use-by date of today or later.")

    def test_assisted_listing_prevents_self_approval_and_admin_bypass(self):
        reviewer=sign_as(self.reviewer)
        data=listing_data("COW")
        data.update({"assist-seller":self.seller.email,"assist-consent":"Seller consent recorded on test call.","submit":"1"})
        response=reviewer.post(reverse("assisted_listing",args=["cow"]),data)
        self.assertEqual(response.status_code,302,response.content[:500])
        listing=Listing.objects.get()
        self.assertEqual(listing.seller,self.seller)
        self.assertEqual(listing.current.author,self.reviewer)
        task=listing.current.reviews.get()
        self.assertEqual(reviewer.post(reverse("review_claim",args=[task.pk])).status_code,409)
        self.assertEqual(sign_as(self.admin).post(reverse("review_detail",args=[task.pk]),
            {"decision":"APPROVED","checklist":"on","notes":"Bypass"}).status_code,403)
        admin=sign_as(self.admin)
        self.assertEqual(admin.post(reverse("admin_assign",args=[task.pk]),{"reviewer":self.second.pk}).status_code,302)
        other=sign_as(self.second)
        self.assertEqual(other.post(reverse("review_detail",args=[task.pk]),
            {"decision":"APPROVED","checklist":"on","notes":"Independent review","photo_checks":["FRONT","LEFT","RIGHT","REAR","SAME","CLEAR"]}).status_code,302)
        self.assertTrue(public_listings().filter(pk=listing.pk).exists())

    def test_appeal_requires_different_reviewer(self):
        listing,seller=self.create("EQUIPMENT")
        seller.post(reverse("listing_submit",args=[listing.pk]))
        self.decide(listing,"REJECTED")
        self.assertEqual(seller.post(reverse("listing_appeal",args=[listing.pk]),{"reason":"Review the evidence again."}).status_code,302)
        task=listing.current.reviews.get(decision="")
        self.assertEqual(sign_as(self.reviewer).post(reverse("review_claim",args=[task.pk])).status_code,409)
        self.decide(listing,"APPROVED",self.second)


class TradingTests(MarketTestEnvironment, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seed()

    def listing(self,title):
        return public_listings().get(approved__title=title)

    def test_nearby_catalog_uses_saved_location_and_excludes_unpinned_listings(self):
        buyer=self.member("asha")
        buyer.profile.map_point={"lat":"28.0","lon":"73.3"}
        buyer.profile.save(update_fields=["map_point"])
        response=sign_as(buyer).get(reverse("catalog"),{"nearby":"1","radius":"50"})
        self.assertEqual(response.status_code,200)
        self.assertContains(response,"Sahiwal Cow in Bikaner")
        self.assertNotContains(response,"Gir Dairy Cow")
        self.assertTrue(response.context["nearby_available"])

    def test_unified_identity_search_and_multiseller_checkout(self):
        buyer=self.member("asha")
        client=sign_as(buyer)
        dairy=self.listing("Fresh Cow Milk")
        equipment=self.listing("Stainless Steel Milk Can")
        self.assertContains(client.get(reverse("search"),{"q":"milk","district":"Nashik"}),"Fresh Cow Milk")
        self.assertNotContains(client.get(reverse("category",args=["cows"])),"Jersey Cross Heifer")
        for item in [dairy,equipment]:
            self.assertEqual(client.post(reverse("cart_change",args=[item.pk]),{"quantity":2}).status_code,302)
        self.assertEqual(client.get(reverse("cart")).status_code,200)
        client.post(reverse("switch_mode"),{"mode":"SELLER"})
        self.assertContains(client.get(reverse("seller_dashboard")),"Farm-fresh Cow Ghee")
        self.assertEqual(client.post(reverse("cart_change",args=[dairy.pk]),{"quantity":4}).status_code,403)
        client.post(reverse("switch_mode"),{"mode":"BUYER"})
        self.assertEqual(buyer.cart_lines.count(),2)
        key=uuid4()
        data={"key":key,"fulfilment":"PICKUP","acknowledge":"on"}
        self.assertEqual(client.post(reverse("checkout"),data).status_code,302)
        self.assertEqual(client.post(reverse("checkout"),data).status_code,302)
        rows=list(Order.objects.filter(checkout__key=key))
        self.assertEqual(len(rows),2)
        self.assertEqual({row.buyer_id for row in rows},{buyer.pk})
        self.assertEqual(buyer.cart_lines.count(),0)
        for row in rows:
            seller=sign_as(row.seller,True)
            self.assertEqual(seller.post(reverse("order_transition",args=[row.pk,"confirm"]),{"pickup_instructions":"Collect at the farm gate after calling in messages."}).status_code,302)
            self.assertEqual(seller.post(reverse("order_transition",args=[row.pk,"fulfil"])).status_code,302)
            self.assertEqual(seller.post(reverse("order_transition",args=[row.pk,"payment_report"])).status_code,302)
            self.assertEqual(client.post(reverse("order_transition",args=[row.pk,"payment_confirm"])).status_code,302)
            self.assertEqual(client.post(reverse("order_transition",args=[row.pk,"complete"])).status_code,302)
            row.refresh_from_db()
            line=row.lines.get()
            self.assertEqual(row.state,"COMPLETED")
            line.listing.inventory.refresh_from_db()
            self.assertEqual(line.listing.inventory.reserved,0)
            self.assertEqual(line.listing.inventory.on_hand,23)
            self.assertEqual(client.post(reverse("rating_new",args=["product",line.pk]),{"stars":5,"body":"Test review."}).status_code,302)
            self.assertFalse(Rating.objects.get(order_item=line).published)
        self.assertEqual(client.post(reverse("cart_change",args=[self.listing("Farm-fresh Cow Ghee").pk]),{"quantity":1}).status_code,409)
        self.assertEqual(client.get(reverse("cow_new",args=[self.listing("Gir Dairy Cow").pk])).status_code,403)

    def test_cow_offer_inspection_dual_handover_and_no_other_sale(self):
        cow=self.listing("Gir Dairy Cow")
        buyer=self.member("vivek")
        other=self.member("meera")
        seller=sign_as(cow.seller,True)
        client=sign_as(buyer)
        rival=sign_as(other)
        data={"amount":"70000","purpose":"DAIRY","location":"Pune","message":"Inspect before purchase.",
              "map_latitude":"18.523456","map_longitude":"73.856789"}
        self.assertEqual(client.post(reverse("cart_change",args=[cow.pk]),{"quantity":1}).status_code,409)
        self.assertEqual(client.post(reverse("cow_new",args=[cow.pk]),data).status_code,302)
        self.assertEqual(rival.post(reverse("cow_new",args=[cow.pk]),data).status_code,302)
        first=CowRequest.objects.get(listing=cow,buyer=buyer)
        second=CowRequest.objects.get(listing=cow,buyer=other)
        self.assertEqual(seller.post(reverse("cow_transition",args=[first.pk,"counter"]),{"amount":72000}).status_code,302)
        self.assertEqual(client.post(reverse("cow_transition",args=[first.pk,"accept"])).status_code,302)
        self.assertEqual(seller.post(reverse("cow_transition",args=[second.pk,"accept"])).status_code,302)
        self.assertTrue(public_listings().filter(pk=cow.pk).exists())
        self.assertEqual(seller.post(reverse("cow_transition",args=[first.pk,"reserve"]),{"until":(timezone.localtime()+timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")}).status_code,302)
        self.assertFalse(public_listings().filter(pk=cow.pk).exists())
        self.assertTrue(public_listings(include_reserved=True).filter(pk=cow.pk).exists())
        self.assertContains(rival.get(reverse("listing_detail",args=[cow.pk])),"Currently reserved")
        self.assertEqual(seller.post(reverse("cow_transition",args=[second.pk,"reserve"]),{"until":(timezone.localtime()+timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")}).status_code,409)
        proposal=timezone.localtime()+timedelta(days=7)
        self.assertEqual(seller.post(reverse("cow_transition",args=[first.pk,"inspect"]),
            {"at":proposal.strftime("%Y-%m-%dT%H:%M"),"place":"Farm gate",
             "map_latitude":"19.123456","map_longitude":"74.567891"}).status_code,302)
        first.refresh_from_db()
        self.assertEqual(first.inspection_place,"Farm gate")
        self.assertEqual(first.map_point,{"lat":"18.523456","lon":"73.856789"})
        self.assertEqual(first.inspection_map_point,{"lat":"19.123456","lon":"74.567891"})
        self.assertContains(client.get(reverse("cow_detail",args=[first.pk])),"19.123456")
        self.assertEqual(rival.get(reverse("cow_detail",args=[first.pk])).status_code,404)
        self.assertEqual(client.post(reverse("cow_transition",args=[first.pk,"handover"]),{"acknowledge":"yes"}).status_code,409)
        self.assertEqual(client.post(reverse("cow_transition",args=[first.pk,"inspection_accept"])).status_code,302)
        CowRequest.objects.filter(pk=first.pk).update(inspection_at=timezone.now()-timedelta(minutes=5))
        for participant in (seller,client):
            self.assertEqual(participant.post(reverse("cow_transition",args=[first.pk,"inspected"])).status_code,302)
        for participant in (seller,client):
            self.assertEqual(participant.post(reverse("cow_transition",args=[first.pk,"purchase"])).status_code,302)
        self.assertEqual(seller.post(reverse("cow_transition",args=[first.pk,"transport"]),{"method":"PICKUP","at":(timezone.localtime()+timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),"place":"Farm gate","fee":"0"}).status_code,302)
        self.assertEqual(client.post(reverse("cow_transition",args=[first.pk,"transport_accept"])).status_code,302)
        self.assertEqual(seller.post(reverse("cow_transition",args=[first.pk,"payment_report"])).status_code,302)
        self.assertEqual(client.post(reverse("cow_transition",args=[first.pk,"payment_confirm"])).status_code,302)
        CowRequest.objects.filter(pk=first.pk).update(transport_at=timezone.now()-timedelta(minutes=5))
        self.assertEqual(seller.post(reverse("cow_transition",args=[first.pk,"handover"]),{"acknowledge":"yes"}).status_code,302)
        self.assertEqual(client.post(reverse("cow_transition",args=[first.pk,"handover"]),{"acknowledge":"yes"}).status_code,302)
        cow.refresh_from_db()
        first.refresh_from_db()
        self.assertEqual(cow.state,"SOLD")
        self.assertEqual(first.state,"COMPLETED")
        self.assertEqual(first.offers.count(),2)

    def test_order_dispute_cancellation_and_expiry_release_inventory_once(self):
        buyer=self.member("asha")
        item=self.listing("Fresh Cow Milk")
        svc.set_cart(buyer,item.pk,2)
        order=svc.place_orders(buyer,{"key":uuid4(),"fulfilment":"PICKUP","address":""})[0]
        client=sign_as(buyer)
        response=client.post(reverse("report",args=["order",order.pk]),{"reason":"Example dispute about availability."})
        self.assertEqual(response.status_code,302)
        order.refresh_from_db()
        self.assertEqual(order.state,"DISPUTED")
        case=Case.objects.get(order=order)
        operator=sign_as(User.objects.get(role="ADMIN"))
        self.assertEqual(operator.post(reverse("case_detail",args=[case.pk]),
            {"action":"cancel","reason":"Administrative resolution."}).status_code,302)
        item.inventory.refresh_from_db()
        self.assertEqual(item.inventory.reserved,0)
        svc.set_cart(buyer,item.pk,3)
        order=svc.place_orders(buyer,{"key":uuid4(),"fulfilment":"PICKUP","address":""})[0]
        Order.objects.filter(pk=order.pk).update(expires_at=timezone.now()-timedelta(hours=2))
        call_command("maintain_market",stdout=StringIO())
        call_command("maintain_market",stdout=StringIO())
        order.refresh_from_db()
        item.inventory.refresh_from_db()
        self.assertEqual(order.state,"EXPIRED")
        self.assertEqual(item.inventory.reserved,0)

    def test_private_messaging_escaping_notifications_and_suspension(self):
        buyer=self.member("meera")
        item=self.listing("Fresh Cow Milk")
        client=sign_as(buyer)
        url=client.post(reverse("start_conversation",args=[item.pk])).url
        self.assertEqual(client.post(url,{"body":"<b>Test message</b>"}).status_code,302)
        self.assertContains(client.get(url),"&lt;b&gt;Test message&lt;/b&gt;")
        self.assertEqual(sign_as(self.member("asha")).get(url).status_code,404)
        self.assertEqual(Message.objects.filter(body="<b>Test message</b>").count(),1)
        self.assertTrue(Notice.objects.filter(recipient=item.seller,event="message_received").exists())
        seller_notices = sign_as(item.seller)
        unread = reverse("notices_unread")
        self.assertEqual(Client().get(unread).status_code, 302)
        response = seller_notices.get(unread)
        self.assertEqual(response.json()["user"], item.seller_id)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertGreater(response.json()["unread"], 0)
        buyer_unread = buyer.notices.filter(read_at__isnull=True).count()
        self.assertEqual(client.get(unread).json(), {"user":buyer.pk, "unread":buyer_unread})
        seller_notices.post(reverse("notices_read"))
        self.assertEqual(seller_notices.get(unread).json()["unread"], 0)
        self.assertEqual(client.get(reverse("reviewer_dashboard")).status_code,403)
        self.assertEqual(client.get(reverse("admin_dashboard")).status_code,403)
        seller=sign_as(item.seller,True)
        admin=sign_as(User.objects.get(role="ADMIN"))
        self.assertEqual(admin.post(reverse("admin_account_action",args=[item.seller_id,"suspend"])).status_code,302)
        self.assertEqual(seller.get(reverse("seller_dashboard")).status_code,302)
        self.assertEqual(Client().get(reverse("listing_detail",args=[item.pk])).status_code,404)

    def test_compare_favorites_dairy_expiry_and_csv_access(self):
        buyer=self.member("meera")
        client=sign_as(buyer)
        animal=self.listing("Gir Dairy Cow")
        self.assertEqual(client.post(reverse("favorite_toggle",args=[animal.pk])).status_code,302)
        self.assertContains(client.get(reverse("favorites")),"Gir Dairy Cow")
        self.assertEqual(client.post(reverse("compare_change",args=[animal.pk])).status_code,302)
        self.assertContains(client.get(reverse("compare")),"Gir Dairy Cow")
        milk=self.listing("Fresh Cow Milk")
        svc.set_cart(buyer,milk.pk,1)
        milk.approved.dairy.expiry=timezone.localdate()-timedelta(days=1)
        milk.approved.dairy.save(update_fields=["expiry"])
        self.assertEqual(client.get(reverse("listing_detail",args=[milk.pk])).status_code,404)
        self.assertEqual(client.post(reverse("checkout"),{"key":uuid4(),"fulfilment":"PICKUP","acknowledge":"on"}).status_code,409)
        self.assertEqual(client.post(reverse("admin_export",args=["orders"])).status_code,403)
        admin=sign_as(User.objects.get(role="ADMIN"))
        self.assertEqual(admin.post(reverse("admin_export",args=["orders"])).headers["Content-Type"],"text/csv; charset=utf-8")


class ConcurrencyTests(MarketTestEnvironment,TransactionTestCase):
    def test_competing_checkouts_do_not_oversell(self):
        self.seed()
        product=public_listings().get(approved__title="Fresh Cow Milk")
        product.inventory.on_hand=1
        product.inventory.save(update_fields=["on_hand"])
        buyers=[self.member("asha").pk,self.member("meera").pk]
        for pk in buyers:
            svc.set_cart(User.objects.get(pk=pk),product.pk,1)

        def attempt(pk):
            close_old_connections()
            try:
                svc.place_orders(User.objects.get(pk=pk),{"key":uuid4(),"fulfilment":"PICKUP","address":""})
                return True
            except svc.Conflict:
                return False
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(attempt,buyers))
        self.assertCountEqual(outcomes,[True,False])
        product.inventory.refresh_from_db()
        self.assertEqual(product.inventory.reserved,1)
        self.assertEqual(Order.objects.filter(lines__listing=product).count(),1)
        self.assertEqual(CartItem.objects.filter(listing=product).count(),1)

    def test_backup_and_restore_into_separate_sqlite_database(self):
        if connection.vendor != "sqlite":
            self.skipTest("SQLite backup command")
        self.seed()
        from pathlib import Path
        output=Path(self.temp.name)/"backup.sqlite3"
        call_command("backup_market",str(output),stdout=StringIO())
        with sqlite3.connect(output) as restored:
            self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(),("ok",))
            self.assertEqual(restored.execute("SELECT COUNT(*) FROM market_listing").fetchone(), (Listing.objects.count(),))
            self.assertEqual(restored.execute("SELECT COUNT(*) FROM accounts_user WHERE role='ADMIN'").fetchone(),(1,))

    def test_competing_cow_reservations_create_one_reservation(self):
        self.seed()
        listing=public_listings().get(approved__title="Gir Dairy Cow")
        data={"amount":70000,"purpose":"DAIRY","location":"Pune","message":"Test offer"}
        offers=[svc.create_cow_request(self.member(name),listing.pk,data).pk for name in ("vivek","meera")]

        for pk in offers:
            row=CowRequest.objects.get(pk=pk)
            svc.cow_action(row,row.seller,"accept",{})

        def attempt(pk):
            close_old_connections()
            try:
                row=CowRequest.objects.get(pk=pk)
                svc.cow_action(row,row.seller,"reserve",{"until":timezone.now()+timedelta(days=1)})
                return True
            except svc.Conflict:
                return False
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(attempt,offers))
        self.assertCountEqual(outcomes,[True,False])
        self.assertEqual(CowRequest.objects.filter(listing=listing,holds_cow=True).count(),1)
        winner=listing.cow_requests.get(holds_cow=True)
        svc.cow_action(winner,winner.buyer,"cancel",{"reason":"Test release"})
        self.assertTrue(public_listings().filter(pk=listing.pk).exists())


class DeliveryTests(MarketTestEnvironment,TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seed()

    def test_checkout_validates_delivery_district_and_snapshots_saved_address(self):
        buyer=self.member("asha")
        client=sign_as(buyer)
        item=public_listings().get(approved__title="Fresh Cow Milk")
        other_address=buyer.addresses.create(label="Outside area",line="3 Sample Road",
            district="Satara",locality="Sample town",pin="415001")
        point = {"lat":"19.845612","lon":"74.003212"}
        address=buyer.addresses.create(label="Within area",line="12 Sample Road",
            district="Nashik",locality="Sinnar",pin="422103",map_point=point)
        svc.set_cart(buyer,item.pk,1)
        key=uuid4()
        data={"key":key,"fulfilment":"DELIVERY","acknowledge":"on"}
        self.assertEqual(client.post(reverse("checkout"),{**data,"saved_address":other_address.pk}).status_code,409)
        self.assertFalse(Order.objects.filter(checkout__key=key).exists())
        wrong_state = buyer.addresses.create(label="Same district name",line="Example",district="Nashik",
                                              locality="Example",state="Karnataka")
        self.assertEqual(client.post(reverse("checkout"),{**data,"saved_address":wrong_state.pk}).status_code,409)
        self.assertEqual(client.post(reverse("checkout"),{**data,"saved_address":address.pk}).status_code,302)
        order=Order.objects.get(checkout__key=key)
        self.assertIn("12 Sample Road",order.address)
        self.assertEqual(order.total,72)
        self.assertEqual(order.map_point,point)
        self.assertEqual(order.delivery_district,"Nashik")
        self.assertEqual(order.delivery_state,"Maharashtra")
        self.assertContains(client.get(reverse("order_detail",args=[order.pk])),"19.845612")
        address.line="A different address"
        address.map_point={}
        address.save(update_fields=["line","map_point"])
        order.refresh_from_db()
        self.assertIn("12 Sample Road",order.address)
        self.assertEqual(order.map_point,point)


    def test_checkout_can_snapshot_a_one_time_map_pin(self):
        buyer = self.member("asha")
        listing = public_listings().get(approved__title="Fresh Cow Milk")
        svc.set_cart(buyer,listing.pk,1)
        key = uuid4()
        response = sign_as(buyer).post(reverse("checkout"),{
            "key":key,"fulfilment":"DELIVERY","acknowledge":"on","district":"Nashik","state":"Maharashtra",
            "address":"Illustrative home address","map_latitude":"19.845612","map_longitude":"74.003212",
        })
        self.assertEqual(response.status_code,302)
        order = Order.objects.get(checkout__key=key)
        self.assertEqual(order.map_point,{"lat":"19.845612","lon":"74.003212"})
        self.assertEqual(order.delivery_district,"Nashik")
        self.assertEqual(order.delivery_state,"Maharashtra")


class FreshMarketplaceTests(TestCase):
    def test_empty_marketplace_starts_without_seed_content(self):
        self.assertFalse(User.objects.exists())
        self.assertFalse(Listing.objects.exists())
        self.assertFalse(Order.objects.exists())
        self.assertFalse(CowRequest.objects.exists())
        self.assertContains(self.client.get(reverse("home")), "Approved listings will appear here")
        self.assertContains(self.client.get(reverse("catalog")), "No matching listings")


class WorkspaceNavigationTests(TestCase):
    def test_sidebar_routes_render_for_each_role_and_mode(self):
        member = account("workspace-member@example.test")
        cases = (
            (sign_as(member), "buyer_dashboard"),
            (sign_as(member, seller=True), "seller_dashboard"),
        )
        for client, dashboard in cases:
            response = client.get(reverse(dashboard))
            self.check_sidebar(client, response)
        for role, dashboard in ((User.Role.ADMIN, "admin_dashboard"), (User.Role.REVIEWER, "reviewer_dashboard")):
            client = sign_as(account(f"navigation-{role.lower()}@example.test", role))
            self.check_sidebar(client, client.get(reverse(dashboard)))

    def check_sidebar(self, client, response):
        self.assertContains(response, 'class="workspace-sidebar"')
        self.assertContains(response, 'aria-current="page"')
        self.assertNotContains(response, 'class="mode-strip"')
        for section in response.context["workspace"]["sections"]:
            for item in section["links"]:
                with self.subTest(url=item["url"]):
                    self.assertEqual(client.get(item["url"]).status_code, 200)
