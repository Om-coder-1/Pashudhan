"""Checks for the final shared theme and focused listing route."""
from django.test import TestCase
from django.urls import reverse
from accounts.tests import account
from accounts.models import User
from .tests import sign_as


class ReleaseUITests(TestCase):
    def test_focused_listing_workspace_all_categories(self):
        client = sign_as(account('release-seller@example.test'), True)
        for cat in ('cow', 'dairy', 'equipment'):
            response = client.get(reverse('listing_new', args=[cat]))
            self.assertContains(response, 'data-focused-listing')
            self.assertContains(response, 'css/release.css')
            self.assertContains(response, 'studio-step-heading', count=4)
            self.assertContains(response, 'data-studio-progress-bar')
            self.assertNotContains(response, 'id="primary-navigation"')
            self.assertContains(response, 'name="draft" value="1"', count=1)

    def test_dashboard_metric_destinations(self):
        seller = sign_as(account('release-metrics@example.test'), True)
        response = seller.get(reverse('seller_dashboard'))
        for url in (reverse('seller_dashboard') + '?listings=PUBLISHED',
                    reverse('seller_dashboard') + '?listings=pending',
                    reverse('seller_cows'), reverse('seller_orders')):
            self.assertContains(response, 'href="' + url + '"')
            self.assertEqual(seller.get(url).status_code, 200)
        reviewer = sign_as(account('release-reviewer@example.test', User.Role.REVIEWER))
        response = reviewer.get(reverse('reviewer_dashboard'))
        self.assertContains(response, 'reviewer-intro')
        self.assertContains(response, 'href="' + reverse('review_history') + '"')

    def test_public_home_not_focused(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'id="primary-navigation"')
        self.assertContains(response, 'css/release.css')
        self.assertNotContains(response, 'data-focused-listing')
