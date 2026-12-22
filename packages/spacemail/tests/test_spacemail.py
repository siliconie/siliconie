from unittest import mock
import smtplib

from django.core import mail
from django.core.mail import get_connection

from siliconie.kernel import Address
from siliconie.kernel.delivery import send as kernel_send
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.notifications.application.routing import catalog
from siliconie.notifications.interface import api as notifications
from siliconie.notifications.interface.providers import NotSetUp, Outgoing
from siliconie.notifications.models import Dispatch
from siliconie.spacemail.domain import rules
from siliconie.spacemail.infrastructure import smtp
from support import ProviderTestCase

REAL_CONNECTION = smtp.connection
MESSAGE = Outgoing(channel="email", subject="Paid", body="TZS 5,000 came in.", text="")


def outbox(box):
    return get_connection("django.core.mail.backends.locmem.EmailBackend")


class Spacemail(ProviderTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(smtp, "connection", side_effect=outbox)
        self.connection = patcher.start()
        self.addCleanup(patcher.stop)

    def set_up_mailbox(self, name="SonicPesa"):
        self.as_system("kernel.settings.set", {"key": "spacemail.mailbox", "value": "hello@sonicpesa.example"})
        self.as_system("kernel.settings.set", {"key": "spacemail.from_name", "value": name})
        self.as_system("kernel.secrets.set", {"name": "spacemail/password", "value": "mailbox-pass"})

    def test_it_is_found_as_the_email_provider(self):
        self.assertEqual(catalog(), {"email": ["spacemail"]})

    def test_without_a_mailbox_and_password_it_is_not_set_up(self):
        provider = smtp.Spacemail()
        with system_context(self.root.id) as ctx:
            self.assertFalse(provider.ready(ctx))
            with self.assertRaises(NotSetUp):
                provider.send(ctx, "juma@example.com", MESSAGE)
        self.as_system("kernel.settings.set", {"key": "spacemail.mailbox", "value": "hello@sonicpesa.example"})
        with system_context(self.root.id) as ctx:
            self.assertFalse(provider.ready(ctx))  # still no password

    def test_notifications_are_emailed_from_the_mailbox(self):
        self.set_up_mailbox()
        p, _token = self.person("Asha")
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                [nid] = notifications.notify(ctx, [p.id], "payments.received", "Paid",
                                             body="TZS 5,000 came in.", channels=["email"])
        self.settle()
        sent = mail.outbox[-1]
        self.assertEqual((sent.subject, sent.from_email, sent.to),
                         ("Paid", "SonicPesa <hello@sonicpesa.example>", [p.identifiers.get().value]))
        self.assertTrue(sent.extra_headers["Message-ID"].endswith("@sonicpesa.example>"))
        self.assertEqual(Dispatch.objects.get(notification_id=nid).provider_id, sent.extra_headers["Message-ID"])
        box = self.connection.call_args.args[0]
        self.assertEqual((box.host, box.port, box.security, box.address, box.password),
                         ("mail.spacemail.com", 465, "ssl", "hello@sonicpesa.example", "mailbox-pass"))
        self.assertNotIn("mailbox-pass", repr(box.sender))

    def test_sign_in_codes_go_out_through_it(self):
        self.set_up_mailbox(name="")
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                kernel_send(ctx, Address("email", "juma@example.com"), "notifications.message",
                            {"title": "Your code: 123456"}, sensitive=True)
        self.assertEqual((mail.outbox[-1].subject, mail.outbox[-1].from_email, mail.outbox[-1].to),
                         ("Your code: 123456", "hello@sonicpesa.example", ["juma@example.com"]))

    def test_a_wrong_password_is_not_set_up(self):
        self.set_up_mailbox()
        provider = smtp.Spacemail()
        with mock.patch("django.core.mail.EmailMessage.send", side_effect=smtplib.SMTPAuthenticationError(535, b"no")):
            with system_context(self.root.id) as ctx, self.assertRaises(NotSetUp):
                provider.send(ctx, "juma@example.com", MESSAGE)

    def test_the_connection_signs_in_to_spacemail_over_ssl_or_starttls(self):
        live = REAL_CONNECTION(rules.Mailbox("mail.spacemail.com", 465, rules.SSL, "hello@sonicpesa.example", "pw"))
        self.assertEqual((live.host, live.port, live.username, live.password, live.use_ssl, live.use_tls),
                         ("mail.spacemail.com", 465, "hello@sonicpesa.example", "pw", True, False))
        live = REAL_CONNECTION(rules.Mailbox("mail.spacemail.com", 587, rules.STARTTLS, "hello@sonicpesa.example", "pw"))
        self.assertEqual((live.port, live.use_ssl, live.use_tls), (587, False, True))

    def test_addresses_and_names(self):
        self.assertEqual(rules.address(" hello@bakery.example "), "hello@bakery.example")
        for bad in ("", "nope", "a b@c.example", "<a@b.example>"):
            self.assertIsNone(rules.address(bad))
        self.assertEqual(rules.name("Amina Bakery"), "Amina Bakery")
        self.assertEqual(rules.name("Bad\r\nBcc: x@y.example"), "")


class Layers(LayerTests):
    package = "siliconie.spacemail"
