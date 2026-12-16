import re
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AccountToken, Profile, User

PASSWORD = "Strong-Market-Password_093!"
EMAIL = "new.member@example.test"


def account(email, role=User.Role.USER):
    user = User.objects.create_user(email,email,PASSWORD,email_verified=True,role=role,
                                    first_name=email.split("@")[0])
    Profile.objects.create(user=user,phone="9234501234",district="Pune",locality="Baramati")
    return user


class AccountTests(TestCase):
    @override_settings(REQUIRE_EMAIL_VERIFICATION=True)
    def test_signup_email_activation_login_mode_and_logout(self):
        payload = {"full_name":"Sample Member","email":EMAIL.upper(),"phone":"9876543210",
            "state":"Maharashtra","district":"Pune","locality":"Baramati","language":"en",
            "password1":PASSWORD,"password2":PASSWORD,"accept_terms":"1","role":"ADMIN"}
        self.assertRedirects(self.client.post(reverse("signup"),payload),reverse("login"))
        member = User.objects.get(email=EMAIL)
        self.assertFalse(member.email_verified)
        self.assertEqual(member.role,"USER")
        self.assertEqual(len(mail.outbox),1)
        link = re.search(r"/accounts/verify/[^\s]+/",mail.outbox[0].body).group()
        self.assertEqual(self.client.get(link).status_code,200)
        self.assertFalse(User.objects.get(pk=member.pk).email_verified)
        self.assertRedirects(self.client.post(link),reverse("login"))
        self.assertEqual(self.client.post(link).status_code,404)
        self.assertTrue(User.objects.get(pk=member.pk).email_verified)
        self.assertRedirects(self.client.post(reverse("login"),{"email":EMAIL,"password":PASSWORD}),reverse("dashboard"),fetch_redirect_response=False)
        self.assertEqual(self.client.session["market_mode"],"BUYER")
        self.assertEqual(self.client.session.get_expire_at_browser_close(),True)
        self.assertEqual(self.client.get(reverse("switch_mode")).status_code,405)
        self.assertEqual(self.client.post(reverse("switch_mode"),{"mode":"ADMIN"}).status_code,400)
        self.assertRedirects(self.client.post(reverse("switch_mode"),{"mode":"SELLER"}),reverse("seller_dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]),member.pk)
        self.assertRedirects(self.client.post(reverse("switch_mode"),{"mode":"BUYER"}),reverse("buyer_dashboard"))
        self.assertEqual(User.objects.count(),1)
        self.assertRedirects(self.client.post(reverse("logout")),reverse("home"))

    @override_settings(REQUIRE_EMAIL_VERIFICATION=False)
    @patch("accounts.views.verification_email")
    def test_signup_signs_in_immediately_without_creating_a_verification_token(self, send):
        response = self.client.post(reverse("signup"),{
            "full_name":"Example Member","email":EMAIL,"phone":"9876543210","language":"en",
            "password1":PASSWORD,"password2":PASSWORD,"accept_terms":"1",
        })
        self.assertEqual(response.status_code,302)
        member = User.objects.get(email=EMAIL)
        self.assertFalse(member.email_verified)
        send.assert_not_called()
        self.assertFalse(AccountToken.objects.filter(user=member).exists())
        self.assertEqual(self.client.session["market_mode"],"BUYER")
        self.assertEqual(self.client.get(reverse("cart")).status_code,200)
        self.assertEqual(self.client.post(reverse("switch_mode"),{"mode":"SELLER"}).status_code,302)
        self.assertEqual(self.client.get(reverse("listing_new",args=["cow"])).status_code,200)

    def test_staff_portal_and_reviewer_registration_require_a_valid_invite(self):
        portal = self.client.get(reverse("staff_access"))
        self.assertContains(portal,reverse("admin_login"))
        self.assertContains(portal,reverse("reviewer_login"))
        self.assertContains(portal,reverse("reviewer_register"))
        register = reverse("reviewer_register")
        self.assertContains(self.client.get(register),"Listing Reviewer registration")
        self.assertContains(self.client.post(register,{"invitation":"a"*43}),"This invitation is invalid or has expired.")
        from .security import issue_token
        user = account("admin-for-invite@example.test",User.Role.ADMIN)
        raw = issue_token(AccountToken.Purpose.INVITE,"reviewer-invite@example.test",issuer=user)
        path = reverse("accept_invite",args=[raw])
        self.assertRedirects(self.client.post(register,{"invitation":f"http://localhost{path}"}),path)
        self.assertEqual(User.objects.filter(role=User.Role.REVIEWER).count(),0)

    def test_password_reset_and_remember(self):
        account(EMAIL)
        newpass="Reset-market-417!secure"
        self.assertRedirects(self.client.post(reverse("password_reset"),{"email":EMAIL}),reverse("password_reset_done"))
        link=re.search(r"/accounts/reset/[^\s]+/",mail.outbox[0].body).group()
        response=self.client.get(link)
        self.assertEqual(response.status_code,302)
        self.assertRedirects(self.client.post(response.url,{"new_password1":newpass,"new_password2":newpass}),
                             reverse("password_reset_complete"))
        self.assertEqual(self.client.post(reverse("login"),{"email":EMAIL,"password":newpass,"remember":"1"}).status_code,302)
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_bootstrap_single_admin_and_no_web_suspension(self):
        with patch.dict("os.environ",{"PASHUDHAN_ADMIN_EMAIL":"operator@example.test",
                                      "PASHUDHAN_ADMIN_PASSWORD":PASSWORD}):
            output=StringIO()
            call_command("bootstrap_admin",stdout=output)
            call_command("bootstrap_admin",stdout=output)
        self.assertIn("already exists.",output.getvalue())
        admin=User.objects.get(role=User.Role.ADMIN)
        with self.assertRaises(IntegrityError),transaction.atomic():
            account("second@example.test",User.Role.ADMIN)
        self.client.force_login(admin)
        self.assertEqual(self.client.post(reverse("admin_account_action",args=[admin.pk,"suspend"])).status_code,403)
        self.assertEqual(self.client.post(reverse("switch_mode"),{"mode":"SELLER"}).status_code,403)

    def test_staff_invitation_single_use_expiry_and_revocation(self):
        admin=account("operator@example.test",User.Role.ADMIN)
        self.client.force_login(admin)
        self.assertRedirects(self.client.post(reverse("admin_invite"),{"email":EMAIL,"confirm":"1"}),reverse("admin_users"))
        link=re.search(r"/accounts/accept-invite/[^\s]+/",mail.outbox[0].body).group()
        candidate=Client()
        data={"full_name":"Review Candidate","new_password1":PASSWORD,"new_password2":PASSWORD}
        self.assertRedirects(candidate.post(link,data),reverse("reviewer_login"))
        self.assertEqual(candidate.post(link,data).status_code,404)
        reviewer=User.objects.get(email=EMAIL)
        self.assertEqual(reviewer.role,"REVIEWER")
        candidate.force_login(reviewer)
        self.assertEqual(candidate.get(reverse("reviewer_dashboard")).status_code,200)
        self.assertEqual(candidate.get(reverse("admin_dashboard")).status_code,403)
        self.assertRedirects(self.client.post(reverse("admin_account_action",args=[reviewer.pk,"revoke"])),
                             reverse("admin_user",args=[reviewer.pk]))
        self.assertEqual(candidate.get(reverse("reviewer_dashboard")).status_code,302)
        self.client.post(reverse("admin_invite"),{"email":"expired@example.test","confirm":"1"})
        link=re.search(r"/accounts/accept-invite/[^\s]+/",mail.outbox[-1].body).group()
        AccountToken.objects.filter(email="expired@example.test").update(expires_at=timezone.now())
        self.assertEqual(Client().get(link).status_code,404)

    def test_csrf_and_rate_limit(self):
        guarded=Client(enforce_csrf_checks=True)
        self.assertEqual(guarded.post(reverse("login"),{"email":EMAIL}).status_code,403)
        for _ in range(12):
            self.assertEqual(self.client.post(reverse("login"),{"email":"bad"}).status_code,200)
        response=self.client.post(reverse("login"),{"email":"bad"})
        self.assertEqual(response.status_code,429)
        self.assertIn("Retry-After",response)

    def test_language_switch_persists_and_status_labels(self):
        member=account(EMAIL)
        self.client.force_login(member)
        for language, heading, cow in (("mr","खरेदीदार डॅशबोर्ड","गायी"),("hi","खरीदार डैशबोर्ड","गायें"),
                                       ("en","Buyer dashboard","Cows")):
            self.client.post(reverse("language"),{"language":language,"next":reverse("buyer_dashboard")})
            self.assertEqual(Profile.objects.get(user=member).language,language)
            page=self.client.get(reverse("buyer_dashboard"))
            self.assertContains(page,heading)
            self.assertContains(page,f'lang="{language}"')
            self.assertContains(self.client.get(reverse("category",args=["cows"])),cow)

    def test_address_is_owner_scoped_and_optional_at_signup(self):
        member=account(EMAIL)
        self.client.force_login(member)
        response=self.client.post(reverse("address_new"),{"label":"Farm","line":"24 Sample Lane",
            "district":"Pune","state":"Maharashtra","taluka":"Baramati","locality":"Sample town","pin":"413102"})
        self.assertRedirects(response,reverse("addresses"))
        address=member.addresses.get()
        outsider=Client()
        outsider.force_login(account("other@example.test"))
        self.assertEqual(outsider.get(reverse("address_edit",args=[address.pk])).status_code,404)
        self.assertEqual(outsider.post(reverse("address_remove",args=[address.pk])).status_code,404)
        self.assertRedirects(self.client.post(reverse("address_remove",args=[address.pk])),reverse("addresses"))
