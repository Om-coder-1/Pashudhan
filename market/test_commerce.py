"""Commerce lifecycle regression tests (no live external services)."""
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from django.test import TestCase
from .tests import MarketTestEnvironment, sign_as, listing_data
from .models import CowRequest, Listing, Order, public_listings, CartItem
from . import services as svc


class CommerceTests(MarketTestEnvironment, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seed()

    def listing(self,title):
        return public_listings().get(approved__title=title)

    def request(self):
        listing=self.listing('Gir Dairy Cow')
        buyer=self.member('vivek')
        row=svc.create_cow_request(buyer,listing.pk,{'amount':Decimal('70000'),'purpose':'DAIRY','location':'Pune','message':'Inspection please'})
        svc.cow_action(row,row.seller,'accept',{})
        row.refresh_from_db()
        return row

    def test_optional_reservation_request_release_expiry(self):
        row=self.request()
        self.assertEqual(row.state,'AGREED')
        self.assertFalse(row.holds_cow)
        until=timezone.now()+timedelta(days=2)
        svc.cow_action(row,row.buyer,'request_reservation',{'until':until})
        row.refresh_from_db(); self.assertEqual(row.reservation_requested_until,until)
        self.assertTrue(public_listings().filter(pk=row.listing_id).exists())
        with self.assertRaises(svc.Conflict):
            svc.cow_action(row,row.buyer,'reserve',{'until':until})
        svc.cow_action(row,row.seller,'reserve',{'until':until})
        row.refresh_from_db();self.assertTrue(row.holds_cow)
        self.assertContains(sign_as(row.buyer).get(reverse('catalog'),{'availability':'reserved'}),'Gir Dairy Cow')
        self.assertNotContains(sign_as(row.buyer).get(reverse('catalog'),{'availability':'available'}),'Gir Dairy Cow')
        svc.cow_action(row,row.buyer,'release',{})
        row.refresh_from_db();self.assertEqual(row.state,'AGREED')
        svc.cow_action(row,row.seller,'reserve',{'until':until})
        CowRequest.objects.filter(pk=row.pk).update(reservation_until=timezone.now()-timedelta(seconds=1))
        call_command('maintain_market')
        row.refresh_from_db();self.assertFalse(row.holds_cow);self.assertEqual(row.state,'AGREED')
        self.assertTrue(public_listings().filter(pk=row.listing_id).exists())

    def test_reschedule_decline_and_role_guards(self):
        row=self.request()
        date=timezone.now()+timedelta(days=8)
        svc.cow_action(row,row.buyer,'inspect',{'at':date,'place':'Agreed gate'})
        with self.assertRaises(svc.Conflict):svc.cow_action(row,row.buyer,'inspection_accept',{})
        svc.cow_action(row,row.seller,'inspection_accept',{})
        row.refresh_from_db();self.assertTrue(row.inspection_accepted)
        self.assertContains(sign_as(row.seller,True).get(reverse('seller_dashboard')),'Upcoming inspections')
        with self.assertRaises(svc.Conflict):svc.cow_action(row,row.buyer,'inspected',{})
        svc.cow_action(row,row.seller,'inspect',{'at':date+timedelta(days=1),'place':'New gate'})
        row.refresh_from_db();self.assertFalse(row.inspection_accepted)
        svc.cow_action(row,row.buyer,'inspection_accept',{})
        svc.cow_action(row,row.buyer,'inspection_decline',{})
        row.refresh_from_db();self.assertIsNone(row.inspection_at)
        svc.cow_action(row,row.buyer,'cancel',{'reason':'Not proceeding'})
        row.refresh_from_db();self.assertEqual(row.state,'CANCELLED')
        self.assertTrue(public_listings().filter(pk=row.listing_id).exists())
        with self.assertRaises(svc.Conflict):svc.cow_action(row,row.seller,'purchase',{})

    def test_buy_now_isolated_from_other_cart_items_and_delivery_tracking(self):
        buyer=self.member('asha');client=sign_as(buyer)
        milk=self.listing('Fresh Cow Milk');equipment=self.listing('Stainless Steel Milk Can')
        svc.set_cart(buyer,milk.pk,1)
        response=client.post(reverse('cart_change',args=[equipment.pk]),{'quantity':1,'buy_now':'1'})
        self.assertRedirects(response,reverse('checkout',query={'listing':equipment.pk}))
        self.assertContains(client.get(response.url),equipment.approved.title)
        self.assertNotContains(client.get(response.url),milk.approved.title)
        response=client.post(reverse('checkout'),{'key':str(uuid4()),'listing':equipment.pk,'fulfilment':'DELIVERY','address':'Test address','district':'Satara','state':'Maharashtra','acknowledge':'on'})
        self.assertEqual(response.status_code,302)
        order=Order.objects.get(buyer=buyer)
        self.assertEqual(order.lines.get().listing_id,equipment.pk)
        self.assertTrue(CartItem.objects.filter(buyer=buyer,listing=milk).exists())
        seller=sign_as(order.seller,True)
        for action in ('confirm','prepare'):
            self.assertEqual(seller.post(reverse('order_transition',args=[order.pk,action])).status_code,302)
        at=timezone.localtime()+timedelta(hours=1)
        self.assertEqual(seller.post(reverse('order_transition',args=[order.pk,'schedule']),{'at':at.strftime('%Y-%m-%dT%H:%M'),'note':'Contact at gate'}).status_code,302)
        self.assertEqual(seller.post(reverse('order_transition',args=[order.pk,'fulfil'])).status_code,302)
        self.assertContains(client.get(reverse('order_detail',args=[order.pk])),'Contact at gate')
        self.assertEqual(seller.post(reverse('order_transition',args=[order.pk,'payment_report'])).status_code,302)
        self.assertEqual(client.post(reverse('order_transition',args=[order.pk,'payment_confirm'])).status_code,302)
        self.assertEqual(client.post(reverse('order_transition',args=[order.pk,'complete'])).status_code,302)
        order.refresh_from_db();self.assertEqual(order.state,'COMPLETED')

    def test_listing_delivery_configuration_is_saved_in_revision(self):
        seller=sign_as(self.member('asha'),True)
        data=listing_data('EQUIPMENT')
        data.update(fulfilment='BOTH',delivery_fee='125.50',delivery_districts='Pune, Satara',service_area='Delivery next day',submit='1')
        response=seller.post(reverse('listing_new',args=['equipment']),data)
        self.assertEqual(response.status_code,302)
        revision=Listing.objects.latest('pk').current
        self.assertEqual(revision.delivery_fee,Decimal('125.50'))
        self.assertEqual(revision.delivery_districts,'Pune, Satara')
        self.assertEqual(revision.service_area,'Delivery next day')
