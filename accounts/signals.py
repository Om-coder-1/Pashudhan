from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver


@receiver(user_logged_in)
def initialize_session(sender, request, user, **kwargs):
    if request is not None:
        request.session["account_version"] = user.session_version
        request.session["market_mode"] = "BUYER"
