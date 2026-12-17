"""Regression checks for the separated public and workspace interfaces."""
from django.test import TestCase
from django.urls import reverse
from accounts.tests import account
from accounts.models import User
from .tests import sign_as


class UIRefreshTests(TestCase):
    def test_home_and_workspace_have_distinct_navigation(self):
        user=account('layout-check@example.test')
        client=sign_as(user)
        self.assertContains(client.get(reverse('home')), 'id="primary-navigation"')
        for route in ('buyer_dashboard','catalog'):
            page=client.get(reverse(route))
            self.assertContains(page,'class="workspace-header"')
            self.assertNotContains(page,'id="primary-navigation"')
            self.assertNotContains(page,'class="site-footer"')
        for route,role in [('reviewer_dashboard',User.Role.REVIEWER),('admin_dashboard',User.Role.ADMIN)]:
            page=sign_as(account(f'layout-{role.lower()}@example.test',role)).get(reverse(route))
            self.assertContains(page,'class="workspace-header"')
            self.assertNotContains(page,'id="primary-navigation"')

    def test_seller_creation_and_management_are_distinct(self):
        client=sign_as(account('layout-seller@example.test'),True)
        overview=client.get(reverse('seller_dashboard'))
        self.assertContains(overview,'data-live-panel="seller-metrics"')
        self.assertNotContains(overview,'class="draft-section"')
        selector=client.get(reverse('seller_dashboard'),{'create':'1'})
        self.assertContains(selector,'id="create-listing"')
        self.assertNotContains(selector,'data-live-panel="seller-metrics"')
        self.assertNotContains(selector,'data-live-panel="seller-listings"')
        manage=client.get(reverse('seller_dashboard'),{'listings':'all'})
        self.assertContains(manage,'class="draft-section"')
        self.assertNotContains(manage,'data-live-panel="seller-metrics"')
        self.assertNotContains(manage,'id="create-listing"')
        for category in ('cow','dairy','equipment'):
            wizard=client.get(reverse('listing_new',args=[category]))
            self.assertEqual(wizard.status_code,200)
            self.assertEqual(len(wizard.context['sections']),4)
            self.assertContains(wizard,'data-step-panel="1"')
            self.assertContains(wizard,'name="draft" value="1"',count=1)
            self.assertNotContains(wizard,'id="primary-navigation"')
        self.assertContains(client.get(reverse('listing_new',args=['cow'])),'guide-FRONT.webp')
