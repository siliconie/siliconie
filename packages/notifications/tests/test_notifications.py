from unittest import mock
import io
from contextlib import ExitStack
from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from siliconie.kernel import Address, Forbidden, Incoming, Invalid, NotFound, plugin, registry
from siliconie.kernel.contracts import receiver_for
from siliconie.kernel.delivery import send as kernel_send
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.notifications.application import routing
from siliconie.notifications.interface import api
from siliconie.notifications.interface.providers import (AddressGone, Outgoing, Provider, Receipt,
                                                          Sent)
from siliconie.notifications.models import Device, Dispatch, Notification
from support import NotificationsTestCase


class Recording(Provider):
    """Keeps what it is asked to send."""

    def __init__(self, ready=True, fails=False):
        self.sent, self.is_ready, self.fails = [], ready, fails

    def ready(self, ctx):
        return self.is_ready

    def send(self, ctx, to, message: Outgoing):
        if self.fails:
            raise RuntimeError("the service is down")
        self.sent.append((to, message))
        return Sent(provider_id=f"{self.plugin}-{len(self.sent)}")


@plugin("fake_push")
class FakePush(Recording):
    """A token named "gone" is one the push service has forgotten."""

    channel = "push"

    def send(self, ctx, to, message):
        if to == "gone":
            raise AddressGone()
        return super().send(ctx, to, message)


@plugin("fake_mail")
class FakeMail(Recording):
    channel = "email"


@plugin("fake_sms")
class FakeSms(Recording):
    channel = "sms"
    receipts = True

    def receive(self, ctx, incoming):
        if incoming.headers.get("x-signature") != "right":
            raise Forbidden()
        return [Receipt(provider_id=incoming.query["id"], delivered=incoming.query["status"] == "ok")]


@plugin("other_sms")
class OtherSms(Recording):
    channel = "sms"


class Base(NotificationsTestCase):
    def setUp(self):
        super().setUp()
        self.push, self.mail, self.sms, self.other = FakePush(), FakeMail(), FakeSms(), OtherSms()
        self.use(self.push, self.mail, self.sms, self.other)
        self.p, self.token = self.person("Asha")
        self.q, self.q_token = self.person("Juma")

    def notify(self, people, type_="form.response.submitted", title="A new answer", **kw):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                ids = api.notify(ctx, [p.id for p in people], type_, title, **kw)
        self.settle()
        return ids

    def use(self, *providers):
        stack = ExitStack()
        stack.enter_context(registry.use("notifications.provider", *providers))
        self.addCleanup(stack.close)

    def phone(self, person, number="+255700000001"):
        from siliconie.identity.models import Identifier

        Identifier.objects.create(person_id=person.id, kind="phone", value=number, verified_at=timezone.now(),
                                  created_at=timezone.now())

    def inbox(self, token, **kw):
        return self.call("notifications.inbox.list", kw, token=token)


class Inbox(Base):
    def test_the_recipient_is_pushed_new_notifications_and_read_counts(self):
        from siliconie.kernel.contracts import Push

        class Recorder(Push):
            def __init__(self):
                self.sent = []

            def push(self, people, kind, data):
                self.sent.append(([str(p) for p in people], kind, dict(data)))

        heard = Recorder()
        with registry.use("kernel.push", heard):
            [nid] = self.notify([self.p])
            self.assertEqual(heard.sent, [([str(self.p.id)], "notifications.new",
                                           {"notification": str(nid), "type": heard.sent[0][2]["type"],
                                            "unread": 1})])
            self.call("notifications.inbox.read", {"id": str(nid)}, token=self.token)
            self.assertEqual(heard.sent[-1], ([str(self.p.id)], "notifications.read", {"unread": 0}))

    def test_a_notification_reaches_the_inbox_and_is_read(self):
        [nid] = self.notify([self.p], body="Juma answered it.", link="/forms/1")
        out = self.inbox(self.token)
        self.assertEqual(out["unread"], 1)
        self.assertEqual([(n["title"], n["body"], n["link"], n["read"]) for n in out["items"]],
                         [("A new answer", "Juma answered it.", "/forms/1", False)])
        self.assertEqual(self.inbox(self.q_token)["items"], [])
        with self.assertRaises(NotFound):
            self.call("notifications.inbox.read", {"id": str(nid)}, token=self.q_token)
        self.call("notifications.inbox.read", {"id": str(nid)}, token=self.token)
        self.assertEqual(self.call("notifications.inbox.count", token=self.token), {"unread": 0})
        self.call("notifications.inbox.read", {"id": str(nid), "read": False}, token=self.token)
        self.assertEqual(self.inbox(self.token, unread=True)["unread"], 1)

    def test_notifications_another_system_sent_are_kept_in_order_and_sent_nowhere(self):
        from datetime import timedelta

        from django.utils import timezone

        from siliconie.notifications.interface import api

        old, older = timezone.now() - timedelta(days=3), timezone.now() - timedelta(days=9)
        made = api.bring_in([
            {"recipient": self.p.id, "container": self.root.id, "type": "legacy.success", "title": "Paid",
             "body": "Your payment of 5,000.00 TZS has been received.", "created_at": old, "read": False},
            {"recipient": self.p.id, "container": self.root.id, "type": "legacy.info", "title": "Welcome",
             "created_at": older, "read": True}])
        self.assertEqual(made, 2)
        out = self.inbox(self.token)
        self.assertEqual([(n["title"], n["read"]) for n in out["items"]], [("Paid", False), ("Welcome", True)])
        self.assertEqual(out["unread"], 1)
        self.assertEqual((self.push.sent, self.mail.sent, self.sms.sent), ([], [], []))

    def test_newest_first_in_pages_and_read_all(self):
        for i in range(3):
            self.notify([self.p], title=f"Number {i}")
        first = self.inbox(self.token, limit=2)
        self.assertEqual([n["title"] for n in first["items"]], ["Number 2", "Number 1"])
        rest = self.inbox(self.token, limit=2, cursor=first["next"])
        self.assertEqual([n["title"] for n in rest["items"]], ["Number 0"])
        self.assertEqual(self.call("notifications.inbox.read_all", token=self.token), {"read": 3})
        self.assertEqual(self.inbox(self.token, unread=True)["items"], [])

    def test_what_a_notification_must_be(self):
        for kw, field in (({"type_": "Bad"}, "type"), ({"title": ""}, "title"),
                          ({"link": "javascript:alert(1)"}, "link"), ({"link": "//evil.example"}, "link"),
                          ({"channels": ["Fax!"]}, "channels")):
            with self.assertRaises(Invalid) as caught:
                self.notify([self.p], **kw)
            self.assertIn(field, caught.exception.fields)

    def test_waiting_answers_what_came_since(self):
        start = self.call("notifications.inbox.wait", {"timeout": 0}, token=self.token)
        self.assertEqual(start["items"], [])
        self.notify([self.p], title="Fresh")
        out = self.call("notifications.inbox.wait", {"since": start["now"], "timeout": 0}, token=self.token)
        self.assertEqual(([n["title"] for n in out["items"]], out["unread"]), (["Fresh"], 1))
        again = self.call("notifications.inbox.wait", {"since": out["now"], "timeout": 0}, token=self.token)
        self.assertEqual(again["items"], [])

    def test_a_notification_can_wait_until_later(self):
        [nid] = self.notify([self.p], at=timezone.now() + timedelta(hours=1))
        self.assertEqual(self.inbox(self.token)["items"], [])
        Notification.objects.filter(id=nid).update(scheduled_for=timezone.now() - timedelta(seconds=1))
        self.as_system("notifications.release", {"ids": [str(nid)]})
        self.assertEqual(len(self.inbox(self.token)["items"]), 1)


class Channels(Base):
    def delivery(self, nid):
        return Notification.objects.get(id=nid).delivery

    def test_email_goes_to_a_verified_address_unless_muted(self):
        [nid] = self.notify([self.p], channels=["email"], body="Open it.", link="/forms/1")
        self.assertEqual(self.delivery(nid), {"email": "sent"})
        to, message = self.mail.sent[-1]
        self.assertTrue(to.startswith("asha-"))
        self.assertEqual(message.subject, "A new answer")
        self.assertIn("Open it.", message.body)
        self.assertEqual(Dispatch.objects.get(notification_id=nid).provider, "fake_mail")
        self.call("notifications.preference.set", {"channel": "email", "type": "form", "enabled": False},
                  token=self.token)
        [muted] = self.notify([self.p], channels=["email"])
        self.assertEqual(self.delivery(muted), {"email": "muted"})
        self.call("notifications.preference.set",
                  {"channel": "email", "type": "form.response.submitted", "enabled": True}, token=self.token)
        [back] = self.notify([self.p], channels=["email"])
        self.assertEqual(self.delivery(back), {"email": "sent"})  # the most specific choice counts
        self.assertEqual(len(self.inbox(self.token)["items"]), 3)  # the inbox keeps them all
        listed = self.call("notifications.preference.list", token=self.token)["items"]
        self.assertEqual([(p["type"], p["enabled"]) for p in listed],
                         [("form", False), ("form.response.submitted", True)])

    def test_no_phone_no_sms(self):
        [nid] = self.notify([self.p], channels=["sms"])
        self.assertEqual(self.delivery(nid), {"sms": "no_address"})

    def test_push_goes_to_one_app_per_phone(self):
        for token, app, phone in (("shop", "shop", "phone1"), ("form-app", "form", "phone1"),
                                  ("tablet", "", "tablet1"), ("gone", "form", "phone2")):
            self.call("notifications.device.register", {"token": token, "platform": "android", "app": app,
                                                        "device_id": phone}, token=self.token)
        [nid] = self.notify([self.p], app="form", link="/forms/1")
        self.assertEqual(self.delivery(nid), {"push": "sent"})
        self.assertEqual(sorted(t for t, _message in self.push.sent), ["form-app", "tablet"])
        self.assertEqual(self.push.sent[0][1].data["link"], "/forms/1")
        self.assertFalse(Device.objects.filter(token="gone").exists())  # Firebase forgot it, so do we
        [other] = self.notify([self.q])
        self.assertEqual(self.delivery(other), {"push": "no_device"})

    def test_a_token_moves_to_whoever_registers_it(self):
        self.call("notifications.device.register", {"token": "t1", "platform": "ios"}, token=self.token)
        self.call("notifications.device.register", {"token": "t1", "platform": "ios"}, token=self.q_token)
        self.assertEqual(self.call("notifications.device.list", token=self.token)["items"], [])
        self.assertEqual(len(self.call("notifications.device.list", token=self.q_token)["items"]), 1)
        self.call("notifications.device.unregister", {"token": "t1"}, token=self.q_token)
        self.assertFalse(Device.objects.exists())

    def test_a_provider_without_credentials_is_not_set_up(self):
        self.use(FakePush(ready=False))
        self.call("notifications.device.register", {"token": "t1", "platform": "android"}, token=self.token)
        [nid] = self.notify([self.p])
        self.assertEqual(self.delivery(nid), {"push": "not_set_up"})
        [none] = self.notify([self.p], channels=["whatsapp"])  # no provider serves it
        self.assertEqual(self.delivery(none), {"whatsapp": "not_set_up"})


class Routing(Base):
    def delivery(self, nid):
        return Notification.objects.get(id=nid).delivery

    def test_channels_are_what_the_providers_serve(self):
        self.assertEqual(routing.catalog(), {"push": ["fake_push"], "email": ["fake_mail"],
                                             "sms": ["fake_sms", "other_sms"]})
        out = self.call("notifications.preference.list", token=self.token)
        self.assertEqual(out["channels"], ["email", "push", "sms"])

    def test_a_failing_provider_falls_back_to_the_next(self):
        self.phone(self.p)
        self.use(self.push, FakeSms(fails=True), self.other)
        [nid] = self.notify([self.p], channels=["sms"], body="Hi.", link="/x")
        self.assertEqual(self.delivery(nid), {"sms": "sent"})
        self.assertEqual(self.other.sent[0][0], "+255700000001")
        self.assertEqual(self.other.sent[0][1].text, "A new answer\nHi.\n/x")

    def test_a_place_chooses_its_own_order(self):
        self.phone(self.p)
        self.as_system("kernel.settings.set", {"key": "notifications.routes", "value": {"sms": ["other_sms"]}})
        [nid] = self.notify([self.p], channels=["sms"])
        self.assertEqual((len(self.sms.sent), len(self.other.sent)), (0, 1))
        self.assertEqual(Dispatch.objects.get(notification_id=nid).provider, "other_sms")

    def test_receipts_say_what_became_of_a_message(self):
        self.phone(self.p)
        [nid] = self.notify([self.p], channels=["sms"])
        receiver = receiver_for("notifications.fake_sms")
        with system_context(self.root.id) as ctx:
            with self.assertRaises(Forbidden):
                receiver.receive(ctx, Incoming("notifications.fake_sms", b"", {}, {"id": "fake_sms-1",
                                                                                  "status": "ok"}))
            status = receiver.receive(ctx, Incoming("notifications.fake_sms", b"", {"x-signature": "right"},
                                                    {"id": "fake_sms-1", "status": "ok"}))
            self.assertEqual(status, 200)
            with self.assertRaises(NotFound):  # this provider takes no receipts
                receiver.receive(ctx, Incoming("notifications.other_sms", b"", {}, {}))
        self.assertEqual(self.delivery(nid), {"sms": "delivered"})

    def test_the_kernels_messages_go_through_the_providers(self):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                kernel_send(ctx, Address("email", "juma@example.com"), "notifications.message",
                            {"title": "Your code: 123456"}, sensitive=True)
        to, message = self.mail.sent[-1]
        self.assertEqual((to, message.subject, message.sensitive), ("juma@example.com", "Your code: 123456", True))

    def test_staff_see_the_providers_and_test_one(self):
        with system_context(self.root.id) as ctx:
            sms = {c["channel"]: c for c in routing.overview(ctx)}["sms"]
            self.assertEqual([(p["name"], p["ready"], p["hook"]) for p in sms["providers"]],
                             [("fake_sms", True, "notifications.fake_sms"), ("other_sms", True, None)])
            self.assertEqual(routing.test(ctx, "email", "fake_mail", self.p.id, ["asha@example.com"]),
                             {"provider": "fake_mail", "provider_id": "fake_mail-1"})
            with self.assertRaises(Invalid) as caught:
                routing.test(ctx, "sms", "fake_sms", self.p.id, [])
            self.assertEqual(caught.exception.fields, {"channel": "no_address"})
            with self.assertRaises(NotFound):
                routing.test(ctx, "sms", "fake_mail", self.p.id, ["x"])


class Sending(Base):
    def test_owners_send_to_their_members(self):
        boss, boss_token, org = self.owner("Boss")
        self.call("container.update", {"visibility": "public"}, token=boss_token, container=org["id"],
                  audience="manage")
        self.call("container.join", token=self.token, container=org["id"])
        out = self.call("notifications.send", {"title": "Meeting at 10", "everyone": True}, token=boss_token,
                        container=org["id"], audience="manage")
        self.assertEqual(out["sent"], 2)  # the boss and Asha
        self.assertEqual([n["title"] for n in self.inbox(self.token)["items"]], ["Meeting at 10"])
        with self.assertRaises(Invalid) as caught:
            self.call("notifications.send", {"title": "Hi", "to": [str(self.q.id)]}, token=boss_token,
                      container=org["id"], audience="manage")
        self.assertEqual(caught.exception.fields, {"to": "not_member"})
        with self.assertRaises(Forbidden):
            self.call("notifications.send", {"title": "Hi", "everyone": True}, token=self.token,
                      container=org["id"], audience="manage")

    def test_closing_an_account_forgets_its_notifications(self):
        self.notify([self.p])
        self.call("notifications.device.register", {"token": "t1", "platform": "web"}, token=self.token)
        from siliconie.notifications.application import personal

        with system_context(self.root.id) as ctx:
            self.assertEqual(len(personal.export(ctx, self.p.id)["notifications"]), 1)
            self.assertEqual(personal.erase(ctx, self.p.id), 2)
            self.assertIsNone(personal.export(ctx, self.p.id))


class Layers(LayerTests):
    package = "siliconie.notifications"


class BroadcastTests(NotificationsTestCase):
    def setUp(self):
        super().setUp()
        self.push, self.mail, self.sms = FakePush(), FakeMail(), FakeSms()
        stack = ExitStack()
        stack.enter_context(registry.use("notifications.provider", self.push, self.mail, self.sms))
        self.addCleanup(stack.close)
        self.staff, self.staff_token = self.person("Staff")
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_authority_grant", str(self.staff.id), "super_admin", stdout=io.StringIO())
        self.settle()
        self.mail.sent.clear()  # the staff member is emailed their new role: not part of the broadcast
        Notification.objects.all().delete()
        self.asha, _ = self.person("Asha")
        self.juma, _ = self.person("Juma")

    def platform(self, operation, data):
        return self.call(operation, data, token=self.staff_token, audience="platform")

    def test_preview_counts_everyone_and_their_addresses(self):
        out = self.platform("notifications.broadcast.preview", {"everyone": True})
        self.assertEqual(out["people"], 3)
        self.assertTrue(out["counted"])
        self.assertEqual(out["email"], 3)
        self.assertEqual(out["sms"], 0)

    def test_preview_of_chosen_people_drops_repeats(self):
        out = self.platform("notifications.broadcast.preview",
                            {"people": [str(self.asha.id), str(self.asha.id), str(self.juma.id)]})
        self.assertEqual(out["people"], 2)

    def test_send_reaches_everyone_by_email(self):
        out = self.platform("notifications.broadcast.send",
                            {"everyone": True, "title": "Maintenance tonight", "body": "From 22:00.",
                             "channels": ["email"], "expected": 3})
        self.assertEqual((out["people"], out["parts"]), (3, 1))
        self.assertEqual(Notification.objects.filter(title="Maintenance tonight").count(), 3)
        self.assertEqual(len(self.mail.sent), 3)
        self.assertEqual(set(Notification.objects.values_list("sender_id", flat=True)), {self.staff.id})

    def test_send_refused_when_the_audience_changed(self):
        with self.assertRaises(Invalid):
            self.platform("notifications.broadcast.send",
                          {"everyone": True, "title": "Hello", "channels": ["push"], "expected": 2})
        self.assertFalse(Notification.objects.filter(title="Hello").exists())

    def test_nobody_and_no_channel_are_refused(self):
        with self.assertRaises(Invalid):
            self.platform("notifications.broadcast.preview", {})
        with self.assertRaises(Invalid):
            self.platform("notifications.broadcast.send",
                          {"people": [str(self.asha.id)], "title": "Hi", "channels": []})

    def test_members_only_cannot_broadcast(self):
        _, token = self.person("Neema")
        with self.assertRaises(Forbidden):
            self.call("notifications.broadcast.preview", {"everyone": True}, token=token, audience="platform")

    def test_typed_addresses_are_counted_and_cleaned(self):
        out = self.platform("notifications.broadcast.preview",
                            {"emails": ["Guest@Example.com", "guest@example.com", "not an address"],
                             "phones": ["+255 712 345 678", "0712345678"]})
        self.assertEqual(out["people"], 0)
        self.assertEqual(out["typed"], {"email": 1, "sms": 1})
        self.assertEqual(out["unusable"], ["not an address", "0712345678"])  # no calling code is set
        self.assertIn("not an address", out["unusable"])

    def test_local_numbers_take_the_calling_code(self):
        from siliconie.notifications.domain import rules
        self.assertEqual(rules.typed_phone("0712 345 678", "255"), "+255712345678")
        self.assertEqual(rules.typed_phone("255712345678"), "+255712345678")
        self.assertIsNone(rules.typed_phone("0712345678"))
        self.assertIsNone(rules.typed_phone("hello"))

    def test_send_to_typed_addresses_without_an_account(self):
        out = self.platform("notifications.broadcast.send",
                            {"emails": ["guest@example.com"], "phones": ["+255712345678"], "title": "Welcome",
                             "body": "Try SonicPesa.", "link": "/payments", "channels": ["email", "sms"]})
        self.assertEqual((out["people"], out["typed"]), (0, {"email": 1, "sms": 1}))
        self.assertEqual([to for to, _ in self.mail.sent], ["guest@example.com"])
        self.assertEqual([to for to, _ in self.sms.sent], ["+255712345678"])
        self.assertEqual(self.mail.sent[0][1].link, "")  # an app path means nothing to someone with no account
        self.assertFalse(Notification.objects.filter(title="Welcome").exists())

    def test_typed_addresses_follow_the_chosen_channels(self):
        out = self.platform("notifications.broadcast.send",
                            {"people": [str(self.asha.id)], "phones": ["+255712345678"], "title": "Hi",
                             "channels": ["email"]})
        self.assertEqual(out["typed"], {"email": 0, "sms": 0})
        self.assertEqual(self.sms.sent, [])

    def test_send_refuses_what_is_not_an_address(self):
        with self.assertRaises(Invalid):
            self.platform("notifications.broadcast.send",
                          {"emails": ["nope"], "title": "Hi", "channels": ["email"]})


@plugin("keyed_mail")
class KeyedMail(Recording):
    """Ready only where its key is kept: on the platform, or on a place with one of its own."""

    channel = "email"

    def ready(self, ctx):
        return bool(ctx.secret("keyed_mail/key"))

    def send(self, ctx, to, message):
        self.key = ctx.secret("keyed_mail/key")
        return super().send(ctx, to, message)


class PlatformSetup(Base):
    """Staff set the providers up once, on the platform; a business that stands on its own (its own root) sends
    its notices through that setup, unless it has its own."""

    def setUp(self):
        super().setUp()
        self.keyed = KeyedMail()
        self.use(self.keyed)
        self.keep = registry.one("kernel.secret_store")
        self.place = self.call("container.workspace.create", {"kind": "organisation", "name": "Duka"},
                               token=self.token)["id"]

    def send_there(self):
        from uuid import UUID

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.place) as ctx:
                [nid] = api.notify(ctx, [self.p.id], "legacy.payout", "Your payout was paid", channels=["email"],
                                 container=UUID(self.place))
        self.settle()
        return Notification.objects.get(id=nid)

    def test_a_standalone_business_uses_the_platforms_email_setup(self):
        with mock.patch.object(FakeMail, "ready", lambda self, ctx: False):
            self.assertEqual(self.send_there().delivery["email"], "not_set_up")  # set up nowhere
            self.keep.put(self.root.id, "keyed_mail/key", "platform-key", None)
            self.assertEqual(self.send_there().delivery["email"], "sent")
        self.assertEqual(self.keyed.key, "platform-key")

    def test_a_business_with_its_own_setup_keeps_it(self):
        from siliconie.kernel import registry as r

        self.keep.put(self.root.id, "keyed_mail/key", "platform-key", None)
        self.keep.put(r.one("kernel.container_directory").resolve(self.place).id, "keyed_mail/key", "own-key", None)
        with mock.patch.object(FakeMail, "ready", lambda self, ctx: False):
            self.assertEqual(self.send_there().delivery["email"], "sent")
        self.assertEqual(self.keyed.key, "own-key")
