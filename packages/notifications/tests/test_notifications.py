import base64
import json
from contextlib import ExitStack
from datetime import timedelta

from django.core import mail
from django.utils import timezone

from siliconie.kernel import Forbidden, Invalid, NotFound, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.notifications.application.ports import Push, TokenGone
from siliconie.notifications.infrastructure.push import assertion
from siliconie.notifications.interface import api
from siliconie.notifications.models import Device, Notification
from support import NotificationsTestCase


class FakePush(Push):
    """Records pushes; a token named "gone" is one Firebase has forgotten."""

    def __init__(self):
        self.sent = []

    def send(self, ctx, device, message):
        if device.token == "gone":
            raise TokenGone()
        self.sent.append((device.token, message.title, message.data["link"]))


class Base(NotificationsTestCase):
    def setUp(self):
        super().setUp()
        self.push = FakePush()
        stack = ExitStack()
        stack.enter_context(registry.use("notifications.push", self.push))
        self.addCleanup(stack.close)
        self.p, self.token = self.person("Asha")
        self.q, self.q_token = self.person("Juma")

    def notify(self, people, type_="form.response.submitted", title="A new answer", **kw):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                ids = api.notify(ctx, [p.id for p in people], type_, title, **kw)
        self.settle()
        return ids

    def inbox(self, token, **kw):
        return self.call("notifications.inbox.list", kw, token=token)


class Inbox(Base):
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
                          ({"channels": ["fax"]}, "channels")):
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
        self.assertEqual(mail.outbox[-1].subject, "A new answer")
        self.assertIn("Open it.", mail.outbox[-1].body)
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
        self.assertEqual(sorted(t for t, _title, _link in self.push.sent), ["form-app", "tablet"])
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

    def test_without_firebase_credentials_push_is_not_set_up(self):
        from siliconie.notifications.infrastructure.push import FirebasePush

        with registry.use("notifications.push", FirebasePush()):
            self.call("notifications.device.register", {"token": "t1", "platform": "android"}, token=self.token)
            [nid] = self.notify([self.p])
        self.assertEqual(self.delivery(nid), {"push": "not_set_up"})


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


class Firebase(NotificationsTestCase):
    def test_the_assertion_is_signed_with_the_service_account_key(self):
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
        account = {"client_email": "push@example.iam.gserviceaccount.com", "private_key": pem,
                   "token_uri": "https://oauth2.googleapis.com/token"}
        token = assertion(account, 1_700_000_000)
        head, body, signature = token.split(".")

        def unpad(part):
            return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))

        claims = json.loads(unpad(body))
        self.assertEqual((claims["iss"], claims["exp"] - claims["iat"]), (account["client_email"], 3600))
        key.public_key().verify(unpad(signature), f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())


class Layers(LayerTests):
    package = "siliconie.notifications"
