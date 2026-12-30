"""Email from a Spacemail mailbox, over Spacemail's SMTP server: the provider notifications, and the kernel's
messages through it, send email with."""
from __future__ import annotations

import smtplib
from typing import Any

from django.core.mail import EmailMultiAlternatives, get_connection

from siliconie.kernel import new_id, plugin
from siliconie.notifications.interface.providers import NotSetUp, Outgoing, Provider, Sent

from ..application.mailboxes import mailbox_for
from ..domain import rules

TIMEOUT = 20  # seconds
BACKEND = "django.core.mail.backends.smtp.EmailBackend"


def connection(box: rules.Mailbox):
    """A connection to the mailbox's server. Tests replace it."""
    return get_connection(BACKEND, host=box.host, port=box.port, username=box.address, password=box.password,
                          use_ssl=box.security == rules.SSL, use_tls=box.security == rules.STARTTLS,
                          timeout=TIMEOUT, fail_silently=False)


@plugin("spacemail")
class Spacemail(Provider):
    """Email from the mailbox the setting ``spacemail.mailbox`` names, signed in with the secret the setting
    ``spacemail.password`` names."""

    channel = "email"
    address = "email"
    label = "Spacemail"

    def ready(self, ctx: Any) -> bool:
        return mailbox_for(ctx) is not None

    def send(self, ctx: Any, to: str, message: Outgoing) -> Sent:
        box = mailbox_for(ctx)
        if box is None:
            raise NotSetUp()
        domain = box.address.rpartition("@")[2]
        message_id = f"<{new_id()}@{domain}>"
        mail = EmailMultiAlternatives(subject=message.subject, body=message.body, from_email=box.sender, to=[to],
                                      headers={"Message-ID": message_id}, connection=connection(box))
        try:
            if message.html:  # the plain text stays, for mail apps that show only text
                mail.attach_alternative(message.html, "text/html")
            mail.send(fail_silently=False)
        except smtplib.SMTPAuthenticationError:
            raise NotSetUp() from None  # a wrong password: the next provider, not a retry
        return Sent(provider_id=message_id)
