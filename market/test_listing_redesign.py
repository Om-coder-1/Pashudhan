from datetime import timedelta
from decimal import Decimal
from tempfile import TemporaryDirectory
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.db import IntegrityError, transaction
from accounts.tests import account
from accounts.models import User
from .tests import listing_data, picture, sign_as
from .models import Listing, ListingDraft, DraftPhoto, Review, ListingImage, public_listings
from . import services


class ListingRedesignTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=TemporaryDirectory()
        cls.override=override_settings(MEDIA_ROOT=cls.directory.name)
        cls.override.enable()
        super().setUpClass()
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.override.disable()
        cls.directory.cleanup()
    def setUp(self):
        self.seller=account('wizard-seller@example.test')
        self.reviewer=account('wizard-reviewer@example.test',User.Role.REVIEWER)
        self.client=sign_as(self.seller,True)
    def url(self,category='COW'):
        return reverse('listing_new',args=[category.lower()])
    def post(self,category='COW',changes=None):
        data=listing_data(category)
        data.update(submit='1',tag='')
        data.update(changes or {})
        return self.client.post(self.url(category),data)
    def submitted(self,category='COW',changes=None):
        response=self.post(category,changes)
        self.assertEqual(response.status_code,302,(response.context['form'].errors,response.context['details'].errors) if response.context else response.content[:200])
        return Listing.objects.latest('pk')
    def approve(self,row):
        review=row.current.reviews.get()
        services.assign_review(review,self.reviewer,self.reviewer)
        services.decide_review(review,self.reviewer,{'decision':'APPROVED','photo_checks':['FRONT','LEFT','RIGHT','REAR','SAME','CLEAR']})
        row.refresh_from_db()
    def test_minimal_cow_unknown_optional_and_generated_content(self):
        row=self.submitted(changes={'breed':'UNKNOWN','age_months':'','age_range':'UNKNOWN','milk_yield':'','color':'','health':'','reason':'','vet_exam':'','vaccinated':''})
        self.assertIsNone(row.current.cow.age_months)
        self.assertIsNone(row.current.cow.milk_yield)
        self.assertIsNone(row.current.cow.vaccinated)
        self.assertTrue(row.current.generated_content)
        self.assertNotIn('Test COW',row.current.title)
        self.assertFalse(row.current.documents.exists())
        self.approve(row)
        self.assertTrue(public_listings().filter(pk=row.pk).exists())
    def test_cow_condition_matrix(self):
        from .listing_forms import CowForm
        for animal,lactation,yield_value,valid in [('COW','DRY','8',True),('HEIFER','HEIFER','',True),('HEIFER','LACTATING','5',False),('COW','LACTATING','',True),('COW','LACTATING','8.5',True),('COW','UNKNOWN','',True)]:
            with self.subTest(animal=animal,lactation=lactation,yield_value=yield_value):
                data=listing_data('COW',False);data.update(animal=animal,lactation=lactation,milk_yield=yield_value)
                form=CowForm(data)
                self.assertEqual(form.is_valid(),valid,form.errors)
                if valid and lactation!='LACTATING':self.assertIsNone(form.cleaned_data['milk_yield'])
        for status,problem,note,valid in [('PROBLEM','','',False),('TREATMENT','OTHER','',False),('PROBLEM','INJURY','',True),('PROBLEM','OTHER','Leg injury',True)]:
            data=listing_data('COW',False);data.update(health_status=status,health_problem=problem,health_note=note)
            form=CowForm(data);self.assertEqual(form.is_valid(),valid,form.errors)
    def test_draft_empty_resume_private_and_delete(self):
        response=self.client.post(self.url(),{'draft':'1'})
        self.assertEqual(response.status_code,302)
        draft=ListingDraft.objects.get()
        self.assertFalse(Listing.objects.exists())
        self.assertFalse(Review.objects.exists())
        self.assertEqual(self.client.get(response.url).status_code,200)
        other=sign_as(account('other@example.test'),True)
        self.assertEqual(other.get(response.url).status_code,404)
        self.client.post(self.url(),{'draft_id':str(draft.pk),'delete':'1'})
        draft.refresh_from_db();self.assertTrue(draft.deleted)
    def test_photos_survive_validation_error_and_partial_draft(self):
        response=self.client.post(self.url(),{'photo_FRONT':picture('red'),'draft':'1'})
        draft=ListingDraft.objects.get()
        self.assertEqual(draft.images.count(),1)
        self.assertEqual(self.client.get(draft.images.first().url).status_code,200)
        data=listing_data('COW',False);data.update(draft_id=str(draft.pk),submit='1',price='')
        response=self.client.post(self.url(),data)
        self.assertEqual(response.status_code,200)
        self.assertEqual(draft.images.count(),1)
        self.assertFalse(Listing.objects.exists())
    def test_each_required_angle_and_duplicate_content(self):
        for missing in ['FRONT','LEFT','RIGHT','REAR']:
            with self.subTest(missing=missing):
                data=listing_data('COW');data.pop('photo_'+missing);data.update(submit='1',photo_EXTRA1=picture('purple'),photo_EXTRA2=picture('cyan'))
                response=self.client.post(self.url(),data)
                self.assertEqual(response.status_code,200)
                self.assertFalse(Listing.objects.exists())
                ListingDraft.objects.update(deleted=True)
        data=listing_data('COW');data.update(photo_REAR=picture('red'),submit='1')
        self.assertContains(self.client.post(self.url(),data),'already used')
    def test_extras_limits_and_cover(self):
        row=self.submitted(changes={'photo_EXTRA1':picture('purple'),'photo_EXTRA2':picture('cyan')})
        self.assertEqual(row.current.images.count(),6)
        self.assertEqual(row.current.images.first().angle,'LEFT')
        self.assertEqual(row.current.images.filter(angle='EXTRA').count(),2)
        with self.assertRaises(IntegrityError),transaction.atomic():
            image=row.current.images.first()
            ListingImage.objects.create(revision=row.current,file=image.file.name,uploader=self.seller,angle='LEFT')
    def test_reviewer_checks_and_rear_correction_history(self):
        row=self.submitted();old=row.current
        review=old.reviews.get();services.assign_review(review,self.reviewer,self.reviewer)
        with self.assertRaises(services.Conflict):services.decide_review(review,self.reviewer,{'decision':'APPROVED'})
        services.decide_review(review,self.reviewer,{'decision':'CHANGES','notes':'Replace rear photograph','replacement_angles':['REAR']})
        edit=reverse('listing_edit',args=[row.pk]);self.client.get(edit)
        draft=ListingDraft.objects.get(source=old,submitted=None)
        data=listing_data('COW',False);data.update(draft_id=str(draft.pk),submit='1',photo_REAR=picture('cyan'),cover=draft.data['cover'])
        response=self.client.post(edit,data);self.assertEqual(response.status_code,302)
        row.refresh_from_db();self.assertEqual(row.current.images.count(),4)
        self.assertEqual(row.current.images.first().file.name,old.images.first().file.name)
        self.assertEqual(row.current.images.get(angle='FRONT').file.name,old.images.get(angle='FRONT').file.name)
        self.assertNotEqual(row.current.images.get(angle='REAR').file.name,old.images.get(angle='REAR').file.name)
        self.assertTrue(all(p.file.storage.exists(p.file.name) for p in old.images.all()))
    def test_approved_edit_draft_does_not_hide_listing(self):
        row=self.submitted();self.approve(row);old=row.current
        edit=reverse('listing_edit',args=[row.pk]);self.client.post(edit,{'draft':'1','price':''})
        row.refresh_from_db();self.assertEqual(row.current,old)
        self.assertTrue(public_listings().filter(pk=row.pk).exists())
    def test_equipment_conditions_without_brand_or_model(self):
        from .listing_forms import EquipmentForm
        for status,damage,problem,note,valid in [('WORKING','NONE','','',True),('REPAIR','UNKNOWN','','',False),('REPAIR','DAMAGE','MECHANICAL','',True),('NOT_WORKING','DAMAGE','OTHER','',False),('NOT_WORKING','DAMAGE','OTHER','Broken switch',True)]:
            data=listing_data('EQUIPMENT',False);data.update(brand='',model_name='',working_status=status,damage_status=damage,problem=problem,problem_note=note)
            form=EquipmentForm(data);self.assertEqual(form.is_valid(),valid,form.errors)
        row=self.submitted('EQUIPMENT',{'brand':'','model_name':''});self.assertEqual(row.current.equipment.brand,'')
    def test_product_photo_limits(self):
        for category,limit in [('DAIRY',3),('EQUIPMENT',5)]:
            data=listing_data(category);data.update(submit='1',photos=[picture((i*20,20,30)) for i in range(limit+1)])
            self.assertContains(self.client.post(self.url(category),data),'Remove a photograph')
            self.assertFalse(Listing.objects.exists())
            ListingDraft.objects.update(deleted=True)
            data=listing_data(category,False);data['submit']='1'
            self.assertContains(self.client.post(self.url(category),data),'Please add a product photograph')
    def test_fresh_milk_expiry_and_refresh(self):
        row=self.submitted('DAIRY',{'product_code':'MILK','unit':'L','net_quantity':'1','collection_date':timezone.localdate().isoformat(),'availability_session':'MORNING','treatment':'RAW','expiry':'','manufactured':'','storage_code':'','quantity':'10'})
        self.assertIsNone(row.current.dairy.licence_required)
        self.assertIsNone(row.current.dairy.expiry)
        self.approve(row)
        self.assertTrue(public_listings().filter(pk=row.pk).exists())
        row.inventory.available_until=timezone.now()-timedelta(seconds=1);row.inventory.save()
        self.assertFalse(public_listings().filter(pk=row.pk).exists())
        services.set_stock(row,self.seller,8,timezone.localdate(),True)
        self.assertTrue(public_listings().filter(pk=row.pk).exists())
    def test_selling_unit_preserves_integer_reservations(self):
        row=self.submitted('DAIRY',{'unit':'mL','net_quantity':'500','price':'30','quantity':'20'})
        self.approve(row)
        buyer=account('milk-buyer@example.test')
        services.set_cart(buyer,row.pk,2)
        import uuid
        order=services.place_orders(buyer,{'key':uuid.uuid4(),'fulfilment':'PICKUP','address':''})[0]
        self.assertEqual(order.total,Decimal('60'))
        row.refresh_from_db()
        self.assertEqual(row.total_available,'9 litre')
        self.assertEqual(order.lines.get().selling_unit,'500 ml')
        row.inventory.refresh_from_db();self.assertEqual(row.inventory.reserved,2)
    def test_duplicate_submission_token(self):
        page=self.client.get(self.url());draft=page.context['draft']
        data=listing_data('COW');data.update(submit='1',draft_id=str(draft.pk))
        self.assertEqual(self.client.post(self.url(),data).status_code,302)
        self.assertEqual(self.client.post(self.url(),{'draft_id':str(draft.pk),'submit':'1'}).status_code,302)
        self.assertEqual(Listing.objects.count(),1);self.assertEqual(Review.objects.count(),1)

    def test_legacy_cow_assignment_and_custom_content_preserved(self):
        row=self.submitted();self.approve(row)
        old=row.current
        old.structured=False;old.generated_content=False;old.title='Original farmer title';old.description='Original farmer description';old.save()
        old.images.update(angle='')
        self.assertTrue(public_listings().filter(pk=row.pk).exists())
        edit=reverse('listing_edit',args=[row.pk]);page=self.client.get(edit)
        draft=page.context['draft'];photos=list(draft.images.all())
        data=listing_data('COW',False);data.update(submit='1',draft_id=str(draft.pk))
        for slot,photo in zip(('LEFT','FRONT','RIGHT','REAR'),photos):data['assign_'+slot]=str(photo.pk)
        response=self.client.post(edit,data);self.assertEqual(response.status_code,302)
        row.refresh_from_db();self.assertEqual(row.current.title,'Original farmer title')
        self.assertEqual(set(row.current.images.values_list('angle',flat=True)),{'FRONT','LEFT','RIGHT','REAR'})
        self.assertEqual(set(old.images.values_list('angle',flat=True)),{''})

    def test_legacy_twelve_product_photos_retained(self):
        row=self.submitted('DAIRY');self.approve(row)
        old=row.current
        image=old.images.first()
        for index in range(11):ListingImage.objects.create(revision=old,file=image.file.name,uploader=self.seller,position=index+1)
        # Historical files have no draft-path assumption; their provenance is the source revision.
        edit=reverse('listing_edit',args=[row.pk])
        data=listing_data('DAIRY',False);data['submit']='1'
        response=self.client.post(edit,data)
        self.assertEqual(response.status_code,302)
        row.refresh_from_db();self.assertEqual(row.current.images.count(),12)
        self.assertEqual(old.images.count(),12)

    def test_packaged_dates_and_other_equipment_validation(self):
        from .listing_forms import DairyForm,EquipmentForm
        data=listing_data('DAIRY',False);data.update(packaged='True',producer='',ingredients='')
        form=DairyForm(data);self.assertFalse(form.is_valid());self.assertIn('producer',form.errors)
        data.update(producer='Seller brand',ingredients='Cow milk')
        self.assertTrue(DairyForm(data).is_valid())
        data=listing_data('EQUIPMENT',False);data.update(equipment_code='OTHER',equipment_type='')
        self.assertFalse(EquipmentForm(data).is_valid())
        data.update(equipment_type='Farm trolley')
        self.assertTrue(EquipmentForm(data).is_valid())

    def test_refresh_does_not_change_order_snapshot_or_reviewed_price(self):
        import uuid
        row=self.submitted('DAIRY',{'product_code':'MILK','unit':'L','net_quantity':'1','collection_date':timezone.localdate().isoformat(),'availability_session':'BOTH','treatment':'UNKNOWN','expiry':'','quantity':'10'})
        self.approve(row)
        buyer=account('snapshot-buyer@example.test');services.set_cart(buyer,row.pk,2)
        order=services.place_orders(buyer,{'key':uuid.uuid4(),'fulfilment':'PICKUP','address':''})[0]
        line=order.lines.get();deadline=line.available_until;price=line.unit_price
        with self.assertRaises(services.Conflict):services.set_stock(row,self.seller,9,timezone.localdate(),True)
        services.order_action(order,buyer,'cancel','Not collecting today')
        services.set_stock(row,self.seller,7,timezone.localdate(),True)
        line.refresh_from_db();self.assertEqual(line.available_until,deadline);self.assertEqual(line.unit_price,price)
        row.refresh_from_db();self.assertEqual(row.approved.price,price)

    def test_private_fields_never_generated_or_public(self):
        row=self.submitted(changes={'tag':'SECRET-TAG','pickup_address':'SECRET-ADDRESS','health_note':'','seller_note':'Farmer note'})
        self.approve(row)
        public=self.client.get(reverse('listing_detail',args=[row.pk]))
        self.assertNotContains(public,'SECRET-TAG');self.assertNotContains(public,'SECRET-ADDRESS')
        self.assertContains(public,'Farmer note')

    def test_pickup_confirmation_requires_arrangement(self):
        import uuid
        row=self.submitted('EQUIPMENT');self.approve(row)
        buyer=account('pickup-buyer@example.test');services.set_cart(buyer,row.pk,1)
        order=services.place_orders(buyer,{'key':uuid.uuid4(),'fulfilment':'PICKUP','address':''})[0]
        with self.assertRaises(services.Conflict):services.order_action(order,self.seller,'confirm')
        services.order_action(order,self.seller,'confirm','Collect at the village collection point; message to arrange time.')
        self.assertIn('collection point',order.lines.get().pickup_address)
