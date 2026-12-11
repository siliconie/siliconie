from django.core import mail

from siliconie.kernel import Address
from siliconie.kernel.delivery import send as kernel_send
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.notifications.application.routing import catalog
from siliconie.notifications.interface import api as notifications
from siliconie.notifications.models import Dispatch
from siliconie.smtp_mail.domain import rules
from support import ProviderTestCase


class SmtpMail(ProviderTestCase):
    def test_it_is_found_as_the_email_provider(self):
        self.assertEqual(catalog(), {"email": ["smtp_mail"]})

    def test_notifications_are_emailed_from_the_places_address(self):
        p, _token = self.person("Asha")
        self.as_system("kernel.settings.set", {"key": "smtp_mail.from_address",
                                               "value": "Amina Bakery <hello@bakery.example>"})
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                [nid] = notifications.notify(ctx, [p.id], "form.response.submitted", "A new answer",
                                             body="Juma answered.", channels=["email"])
        self.settle()
        sent = mail.outbox[-1]
        self.assertEqual((sent.subject, sent.from_email, sent.to), ("A new answer", "Amina Bakery <hello@bakery.example>",
                                                                      [p.identifiers.get().value]))
        self.assertIn("Juma answered.", sent.body)
        self.assertEqual(Dispatch.objects.get(notification_id=nid).provider_id, sent.extra_headers["Message-ID"])

    def test_sign_in_codes_go_out_through_it(self):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                kernel_send(ctx, Address("email", "juma@example.com"), "notifications.message",
                            {"title": "Your code: 123456"}, sensitive=True)
        self.assertEqual((mail.outbox[-1].subject, mail.outbox[-1].to), ("Your code: 123456", ["juma@example.com"]))
        self.assertIn("@siliconie>", mail.outbox[-1].extra_headers["Message-ID"])

    def test_a_sender_is_an_address(self):
        self.assertEqual(rules.sender("hello@bakery.example"), "hello@bakery.example")
        self.assertEqual(rules.sender("Bakery <hello@bakery.example>"), "Bakery <hello@bakery.example>")
        for bad in ("", "not an address", "a@b.example\nBcc: x@y.example", "Bakery <nope>"):
            self.assertIsNone(rules.sender(bad))


class Layers(LayerTests):
    package = "siliconie.smtp_mail"
