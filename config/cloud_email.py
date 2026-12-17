"""Django mail backend for Brevo's HTTPS transactional API."""
import json
from email.utils import parseaddr
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import logging

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)


def address(value):
    name, email = parseaddr(str(value))
    return {"email": email, **({"name": name} if name else {})}


class BrevoDeliveryError(RuntimeError):
    pass


class BrevoBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        count = 0
        for message in email_messages or []:
            if not message.recipients():
                continue
            payload = {"sender": address(message.from_email or settings.DEFAULT_FROM_EMAIL),
                       "subject": str(message.subject), "textContent": str(message.body)}
            for field, values in (("to", message.to), ("cc", message.cc), ("bcc", message.bcc)):
                if values:
                    payload[field] = [address(value) for value in values]
            if message.reply_to:
                payload["replyTo"] = address(message.reply_to[0])
            for alternative in getattr(message, "alternatives", []):
                if alternative[1] == "text/html":
                    payload["htmlContent"] = str(alternative[0])
            if message.attachments:
                raise BrevoDeliveryError("Attachments are not supported by this backend.")
            req = Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode(),
                          headers={"api-key": settings.BREVO_API_KEY, "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
            try:
                with urlopen(req, timeout=10) as response:
                    if not 200 <= response.status < 300:
                        raise BrevoDeliveryError("Email provider rejected the request.")
                count += 1
            except (HTTPError, URLError, TimeoutError, OSError, BrevoDeliveryError) as error:
                logger.warning("Brevo email request failed (%s, status=%s)", type(error).__name__, getattr(error, "code", "unknown"))
                if not self.fail_silently:
                    raise BrevoDeliveryError("Email delivery request failed. Please try again later.") from None
        return count
