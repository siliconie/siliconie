from django.core import mail
from django.utils import timezone

from siliconie.kernel import (SYSTEM, Address, ConfigurationError, Context, Forbidden, Invalid, NotEntitled, jobs,
                              new_id, registry)
from siliconie.kernel.delivery import Console, render, send
from siliconie.kernel.models import Job
from siliconie.kernel.testing import KernelTestCase, Unlicensed


class Delivery(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.grants.grant(SYSTEM, "kernel.delivery.dispatch", self.org)

    def ctx(self, locale="en"):
        return Context(actor=SYSTEM, container=self.org, request_id=new_id(), now=timezone.now(), locale=locale)

    def test_an_ordinary_message_goes_out_through_a_job(self):
        send(self.ctx(), Address("email", "asha@example.com"), "sample.welcome", {"name": "Asha", "code": "x"})
        self.assertEqual(mail.outbox, [])
        self.assertEqual(Job.objects.get().operation, "kernel.delivery.dispatch")
        jobs.run_due()
        self.assertEqual([(m.subject, m.to) for m in mail.outbox], [("Welcome, Asha", ["asha@example.com"])])

    def test_a_sensitive_message_is_never_stored(self):
        with self.captureOnCommitCallbacks(execute=True):
            send(self.ctx(), Address("email", "asha@example.com"), "sample.welcome",
                 {"name": "Asha", "code": "481516"}, sensitive=True)
            self.assertEqual(mail.outbox, [])
        self.assertFalse(Job.objects.exists())
        self.assertEqual(mail.outbox[0].body, "Your code is 481516.")

    def test_messages_are_rendered_in_the_actors_language(self):
        self.assertEqual(render("sample.welcome", {"name": "Asha", "code": 1}, "sw"),
                         ("Karibu, Asha", "Nambari yako ni 1."))
        self.assertEqual(render("sample.welcome", {"name": "Asha", "code": 1}, "sw-TZ")[0], "Karibu, Asha")
        self.assertEqual(render("sample.welcome", {"name": "Asha", "code": 1}, "fr")[0], "Welcome, Asha")

    def test_addresses_are_checked(self):
        with self.assertRaises(Invalid):
            Address("email", "not-an-address")
        with self.assertRaises(Invalid):
            Address("sms", "0712345678")
        Address("sms", "+255712345678")

    def test_a_channel_nobody_serves_is_refused_when_sending(self):
        with self.assertRaises(ConfigurationError):
            send(self.ctx(), Address("sms", "+255712345678"), "sample.welcome", {"name": "A", "code": 1})

    def test_the_console_is_off_until_chosen(self):
        self.assertNotIn("console", [p.plugin for p in registry.active("kernel.delivery")])
        with self.settings(SILICONIE={"plugins": {"kernel.delivery": ["console"]}}):
            self.assertIsInstance(registry.active("kernel.delivery")[0], Console)

    def test_dispatch_is_for_the_system_only(self):
        token, actor = self.auth.issue()
        self.grants.grant(actor, "kernel.delivery.dispatch", self.org)
        with self.assertRaises(Forbidden) as caught:
            self.call("kernel.delivery.dispatch",
                      {"channel": "email", "to": "a@example.com", "subject": "s", "body": "b"},
                      token=token, container=self.org)
        self.assertEqual(caught.exception.code, "internal_operation")
        self.assertEqual(mail.outbox, [])

    def test_internal_jobs_run_whatever_the_licence(self):
        token, actor = self.auth.issue()
        self.grants.grant(actor, "sample.note.create", self.org)
        send(self.ctx(), Address("email", "asha@example.com"), "sample.welcome", {"name": "Asha", "code": "x"})
        with registry.use("kernel.entitlements", Unlicensed()):
            with self.assertRaises(NotEntitled):
                self.call("sample.note.create", {"title": "x"}, token=token, container=self.org)
            jobs.run_due()
        self.assertEqual([m.to for m in mail.outbox], [["asha@example.com"]])


class EmailLook(KernelTestCase):
    def test_the_layout_escapes_text_links_addresses_and_shows_a_button_only_for_https(self):
        from siliconie.kernel.delivery import Brand, layout

        brand = Brand(name="Shop <b>", color="#22C08A", on_color="#03251A", footer="Dar es Salaam")
        html = layout(brand, "Hi & welcome", "Line one\nline two\n\nSee https://example.com/a?b=1", "Join",
                      "https://example.com/join/x")
        self.assertIn("Shop &lt;b&gt;", html)
        self.assertIn("Hi &amp; welcome", html)
        self.assertIn("Line one<br>line two", html)
        self.assertIn('<a href="https://example.com/a?b=1"', html)
        self.assertIn('href="https://example.com/join/x"', html)
        self.assertIn("background:#22C08A", html)
        self.assertIn("Dar es Salaam", html)
        self.assertNotIn(">Join<", layout(brand, "s", "b", "Join", "http://insecure.example.com"))

    def test_a_bad_colour_or_logo_falls_back(self):
        from siliconie.kernel.delivery import brand_of

        class Ctx:
            def settings(self, key):
                return {"kernel.email.color": "red", "kernel.email.logo": "http://x/logo.png",
                        "kernel.email.brand": "Acme"}.get(key, "")

        b = brand_of(Ctx())
        self.assertEqual((b.name, b.color, b.logo), ("Acme", "#0F766E", ""))
