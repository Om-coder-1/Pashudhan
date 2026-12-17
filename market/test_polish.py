"""Regression coverage for workspace routes and transaction waiting states."""
from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import User
from .tests import MarketTestEnvironment, sign_as
from .models import public_listings, CowRequest
from . import services as svc


class WorkspacePolishTests(MarketTestEnvironment, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seed()

    def test_all_member_dashboard_destinations(self):
        user = self.member('asha')
        for seller, routes in ((False, ('buyer_dashboard','catalog','favorites','compare','cart','buyer_orders','buyer_cows','inbox','addresses','notifications','profile')),
                               (True, ('seller_dashboard','seller_cows','seller_orders','inbox','verification','addresses','notifications','profile'))):
            client = sign_as(user, seller)
            for route in routes:
                with self.subTest(seller=seller, route=route):
                    response = client.get(reverse(route))
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, 'css/polish.css')
                    self.assertContains(response, 'workspace-header')
                    self.assertNotContains(response, 'id="primary-navigation"')

    def test_inspection_waiting_then_confirmation_and_history(self):
        listing = public_listings().get(approved__title='Gir Dairy Cow')
        buyer = self.member('vivek')
        seller = listing.seller
        row = svc.create_cow_request(buyer, listing.pk, {'amount':Decimal('70000'),'purpose':'DAIRY','location':'Pune','message':'Inspection please'})
        svc.cow_action(row, seller, 'accept', {})
        svc.cow_action(row, buyer, 'inspect', {'at':timezone.now()+timedelta(days=1),'place':'Farm gate'})
        svc.cow_action(row, seller, 'inspection_accept', {})
        bc, sc = sign_as(buyer), sign_as(seller,True)
        url = reverse('cow_detail', args=[row.pk])
        for client in (bc,sc):
            response=client.get(url)
            self.assertContains(response,'Inspection completion becomes available at the scheduled time')
            self.assertNotContains(response,'Confirm I completed the inspection')
        CowRequest.objects.filter(pk=row.pk).update(inspection_at=timezone.now()-timedelta(minutes=5))
        self.assertContains(bc.get(url),'Confirm I completed the inspection')
        self.assertEqual(bc.post(reverse('cow_transition',args=[row.pk,'inspected'])).status_code,302)
        self.assertContains(bc.get(url),'Your inspection confirmation is recorded')
        self.assertContains(sc.get(url),'Confirm I completed the inspection')
        self.assertEqual(sc.post(reverse('cow_transition',args=[row.pk,'inspected'])).status_code,302)
        self.assertContains(bc.get(url),'Agree to proceed with purchase')
        self.assertContains(bc.get(reverse('buyer_cows'),{'status':'active'}),'Gir Dairy Cow')
        self.assertNotContains(bc.get(reverse('buyer_cows'),{'status':'completed'}),'Gir Dairy Cow')
        self.assertContains(sc.get(reverse('seller_orders')),'Cattle purchases are managed separately')
        admin = sign_as(User.objects.get(email='operator@example.test'))
        self.assertContains(admin.get(reverse('admin_transactions',args=['requests'])),'Gir Dairy Cow')
        self.assertContains(admin.get(reverse('admin_transactions',args=['orders'])),'Filter transactions')
