"""Email through Django's mail settings (EMAIL_BACKEND, EMAIL_HOST… and DEFAULT_FROM_EMAIL): the provider
notifications, and the kernel's messages through it, send email with."""
from __future__ import annotations

from typing import Any

from django.core.mail import EmailMultiAlternatives

from siliconie.kernel import new_id, plugin
from siliconie.notifications.interface.providers import Outgoing, Provider, Sent

from ..application.senders import sender_for


@plugin("smtp_mail")
class SmtpMail(Provider):
    channel = "email"
    address = "email"
    label = "Email through the server's mail settings (SMTP)"

    def send(self, ctx: Any, to: str, message: Outgoing) -> Sent:
        message_id = f"<{new_id()}@siliconie>"
        mail = EmailMultiAlternatives(subject=message.subject, body=message.body, from_email=sender_for(ctx), to=[to],
                                      headers={"Message-ID": message_id})
        if message.html:  # the plain text stays, for mail apps that show only text
            mail.attach_alternative(message.html, "text/html")
        mail.send(fail_silently=False)
        return Sent(provider_id=message_id)
