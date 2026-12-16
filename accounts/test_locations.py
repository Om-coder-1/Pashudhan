from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from config.locations import reverse_provider
from .tests import PASSWORD, account

POINT = {"lat":"18.523456","lon":"73.856789"}
FORM_PIN = {"map_latitude":POINT["lat"],"map_longitude":POINT["lon"]}
PROVIDER_RESPONSE = b'{"address":{"country_code":"in","state":"Maharashtra","state_district":"Pune District","city":"Pune","county":"Pune City Subdistrict","postcode":"411011","road":"Example Street","house_number":"20"}}'


class MapTests(TestCase):
    @patch("config.locations.urlopen")
    def test_public_provider_gets_rounded_location_and_reuses_cache(self, call):
        call.return_value.__enter__.return_value.read.return_value = PROVIDER_RESPONSE
        lookup = reverse_provider(POINT, exact=True)
        url = call.call_args.args[0].full_url
        self.assertIn("lat=18.52&lon=73.86",url)
        self.assertEqual(lookup["district"],"Pune")
        self.assertEqual(lookup["street"],"")
        self.assertEqual(lookup["pin"],"411011")
        self.assertEqual(lookup,reverse_provider(POINT, exact=False))
        call.assert_called_once()

    def test_endpoint_requires_post_csrf_and_valid_coordinate_pair(self):
        url = reverse("map_reverse")
        self.assertEqual(Client().get(url).status_code,405)
        self.assertEqual(Client(enforce_csrf_checks=True).post(url).status_code,403)
        self.assertEqual(Client().post(url,{"latitude":"18.52"}).status_code,400)
        self.assertEqual(Client().post(url,{"latitude":"100.0","longitude":"72.00"}).status_code,400)

    @patch("config.locations.urlopen")
    def test_search_can_resolve_a_state_outside_maharashtra(self, call):
        call.return_value.__enter__.return_value.read.return_value = (
            b'[{"lat":"26.912434","lon":"75.787271","name":"Jaipur","address":'
            b'{"country_code":"in","ISO3166-2-lvl4":"IN-RJ","city":"Jaipur","county":"Jaipur",'
            b'"postcode":"302001"}}]'
        )
        url = reverse("map_search")
        response = self.client.post(url,{"place":"302001"})
        self.assertEqual(response.status_code,200)
        result = response.json()["results"][0]
        self.assertEqual(result["location"]["state"],"Rajasthan")
        self.assertEqual(result["point"],{"lat":"26.912434","lon":"75.787271"})
        self.assertIn("countrycodes=in",call.call_args.args[0].full_url)
        self.assertEqual(self.client.post(url,{"place":"12 Example Street"}).status_code,400)

    def test_profile_and_address_snapshots_are_private_and_editable(self):
        user = account("map@example.test")
        self.client.force_login(user)
        profile = {"full_name":"Map Account","phone":"9234501234","language":"en","state":"Maharashtra",
                   "district":"Pune","locality":"Pune","taluka":"Pune City","pin":"411011"}
        response = self.client.post(reverse("profile"),{**profile,**FORM_PIN})
        self.assertEqual(response.status_code,302)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.map_point,POINT)
        self.assertContains(self.client.get(reverse("profile")),POINT["lat"])
        saved = self.client.post(reverse("address_new"),{**profile,**FORM_PIN,"label":"Home"})
        self.assertEqual(saved.status_code,302)
        address = user.addresses.get()
        self.assertEqual(address.map_point,POINT)
        self.assertContains(self.client.get(reverse("addresses")),POINT["lat"])
        outsider = Client()
        outsider.force_login(account("outsider@example.test"))
        self.assertEqual(outsider.get(reverse("address_edit",args=[address.pk])).status_code,404)


@override_settings(DEBUG=True, REQUIRE_EMAIL_VERIFICATION=True, LOCAL_EMAIL_VERIFICATION=True, ALLOWED_HOSTS=["localhost","testserver"],
                   EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
class LocalEmailVerificationTests(TestCase):
    @patch("accounts.views.send_mail")
    def test_signup_shows_local_link_only_to_the_signing_up_browser(self, send_mail):
        local = {"HTTP_HOST":"localhost","REMOTE_ADDR":"127.0.0.1"}
        client = Client()
        response = client.post(reverse("signup"),{
            "full_name":"Map Member","email":"local-map@example.test","phone":"9234501234",
            "language":"en","state":"Maharashtra","district":"Pune","locality":"Pune",
            "password1":PASSWORD,"password2":PASSWORD,"accept_terms":"1",**FORM_PIN,
        },**local)
        self.assertEqual(response.status_code,302)
        self.assertContains(client.get(reverse("login"),**local),"Verify this local account")
        self.assertNotContains(Client().get(reverse("login"),**local),"Verify this local account")
        send_mail.assert_called_once()

    def test_only_loopback_can_confirm_an_authenticated_local_account(self):
        user = account("verify-map@example.test")
        user.email_verified = False
        user.save(update_fields=["email_verified"])
        self.client.force_login(user)
        url = reverse("local_verify")
        self.assertEqual(self.client.post(url).status_code,404)
        local = {"HTTP_HOST":"localhost","REMOTE_ADDR":"127.0.0.1"}
        self.assertEqual(self.client.post(url,**{**local,"HTTP_X_FORWARDED_FOR":"203.0.113.1"}).status_code,404)
        response = self.client.post(url,**local)
        self.assertEqual(response.status_code,302)
        self.assertFalse(email_is_verified(user))
        self.assertEqual(self.client.post(response.url,**local).status_code,302)
        self.assertTrue(email_is_verified(user))
        self.assertEqual(self.client.post(response.url,**local).status_code,404)


def email_is_verified(user):
    user.refresh_from_db()
    return user.email_verified
