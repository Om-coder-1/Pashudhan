"""Regression tests for compact listing controls, location reuse and dashboard links."""
from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from accounts.tests import account
from accounts.models import User, Address
from .tests import sign_as, listing_data
from .models import ListingDraft, Review

class StudioTests(TestCase):
    def setUp(self):
        self.seller=account('studio-seller@example.test')
        self.client=sign_as(self.seller,True)
        self.url=reverse('listing_new',args=['cow'])
    def test_compact_fields_and_map_picker(self):
        for cat in ('cow','dairy','equipment'):
            response=self.client.get(reverse('listing_new',args=[cat]))
            self.assertContains(response,'studio-layout')
            self.assertContains(response,'data-studio-title')
            self.assertContains(response,'data-map-gps')
            self.assertContains(response,'name="remember_location"')
        response=self.client.get(self.url)
        self.assertContains(response,'<select name="breed"',html=False)
        self.assertContains(response,'name="animal"')
        self.assertContains(response,'choice-cards')
        self.assertNotContains(response,'name="breed" value="Gir"')
    def test_saved_location_reused_and_only_own_addresses_exposed(self):
        own=Address.objects.create(user=self.seller,label='Farm 1',state='Maharashtra',district='Pune',locality='Baramati',pin='413102',map_point={'lat':'18.15','lon':'74.58'})
        other=account('studio-other@example.test')
        Address.objects.create(user=other,label='Private other location',state='Maharashtra',district='Pune',locality='Pune')
        response=self.client.get(self.url)
        self.assertEqual(response.context['saved_addresses'][0]['id'],own.pk)
        self.assertNotContains(response,'Private other location')
        response=self.client.post(self.url,{**listing_data('COW',photos=False),'draft_id':str(response.context['draft'].pk),'draft':'1','remember_location':'1','map_latitude':'18.15','map_longitude':'74.58'})
        self.assertEqual(response.status_code,302)
        self.seller.profile.refresh_from_db()
        self.assertEqual(self.seller.profile.map_point,{'lat':'18.15','lon':'74.58'})
        response=self.client.get(reverse('listing_new',args=['dairy']))
        self.assertEqual(response.context['form']['locality'].value(),'Baramati')
        self.assertEqual(response.context['form']['map_latitude'].value(),'18.15')
    def test_text_autosave_and_stale_version(self):
        response=self.client.get(self.url)
        draft=response.context['draft'];version=response.context['draft_version']
        payload={'draft_id':str(draft.pk),'autosave':'1','version':version,'breed':'Gir','step':'3','map_latitude':'18.15','map_longitude':'74.58'}
        url=reverse("listing_autosave",args=[draft.pk])
        saved=self.client.post(url,payload)
        self.assertEqual(saved.status_code,200)
        draft.refresh_from_db();self.assertEqual(draft.step,3);self.assertEqual(draft.data['breed'],['Gir'])
        self.assertEqual(self.client.post(url,{**payload,'breed':'Jersey'}).status_code,409)
        draft.refresh_from_db();self.assertEqual(draft.data['breed'],['Gir'])
        other=sign_as(account('studio-outsider@example.test'),True)
        self.assertEqual(other.post(url,payload).status_code,404)
    def test_buyer_links_and_reviewer_queue(self):
        buyer=sign_as(self.seller)
        response=buyer.get(reverse('buyer_dashboard'))
        for name in ('catalog','favorites','cart','buyer_orders','buyer_cows','inbox','compare','addresses'):
            url=reverse(name)
            self.assertContains(response,'href="'+url+'"')
            self.assertEqual(buyer.get(url).status_code,200)
        reviewer=sign_as(account('studio-reviewer@example.test',User.Role.REVIEWER))
        response=reviewer.get(reverse('reviewer_dashboard'),{'q':'no such listing','assigned':'1'})
        self.assertContains(response,'Review centre');self.assertEqual(response.context['tasks'].paginator.count,0)
        self.assertEqual(reviewer.get(reverse('review_history'),{'decision':'CHANGES'}).status_code,200)
        self.assertEqual(buyer.get(reverse('reviewer_dashboard')).status_code,403)
