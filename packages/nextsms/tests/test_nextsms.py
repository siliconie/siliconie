import json
from unittest import mock

from django.utils import timezone

from siliconie.kernel import Address, Forbidden, Incoming
from siliconie.kernel.delivery import send as kernel_send
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.identity.models import Identifier
from siliconie.nextsms.application.accounts import account_for
from siliconie.nextsms.domain import rules
from siliconie.nextsms.infrastructure import client
from siliconie.notifications.application import routing
from siliconie.notifications.application.routing import catalog
from siliconie.notifications.interface import api as notifications
from siliconie.notifications.interface.providers import AddressGone, NotSetUp, Outgoing
from siliconie.notifications.models import Dispatch, Notification
from support import ProviderTestCase

MESSAGE = Outgoing(channel="sms", subject="Paid", body="TZS 5,000 came in.", text="SonicPesa: TZS 5,000 came in.")


def taken(message_id=7391827364512378881):
    return 200, {"messages": [{"to": "255712345678", "messageId": message_id, "smsCount": 1,
                               "status": {"groupId": 18, "groupName": "PENDING", "id": 51,
                                          "name": "ENROUTE (SENT)", "description": "Message sent to next instance"}}]}


def refused(name, group="REJECTED"):
    return 200, {"messages": [{"to": "25571234", "sendReference": 1, "smsCount": 0,
                               "status": {"groupId": 19, "groupName": group, "id": 69, "name": name}}]}


class NextSms(ProviderTestCase):
    def set_up(self, token=True):
        self.as_system("kernel.settings.set", {"key": "nextsms.sender_id", "value": "SonicPesa"})
        if token:
            self.as_system("kernel.secrets.set", {"name": "nextsms/api_token", "value": "tok-123"})

    def test_it_is_found_as_the_sms_provider(self):
        self.assertEqual(catalog(), {"sms": ["nextsms"]})

    def test_without_a_sender_name_and_credentials_it_is_not_set_up(self):
        provider = client.NextSms()
        with system_context(self.root.id) as ctx:
            self.assertFalse(provider.ready(ctx))
            with self.assertRaises(NotSetUp):
                provider.send(ctx, "+255712345678", MESSAGE)
        self.set_up(token=False)
        with system_context(self.root.id) as ctx:
            self.assertFalse(provider.ready(ctx))  # a sender name, but no token or login

    def test_it_sends_with_the_token_and_keeps_the_message_id_whole(self):
        self.set_up()
        provider = client.NextSms()
        with mock.patch.object(client, "post", return_value=taken()) as post, system_context(self.root.id) as ctx:
            sent = provider.send(ctx, "+255712345678", MESSAGE)
        self.assertEqual(sent.provider_id, "7391827364512378881")
        url, body, headers = post.call_args.args
        self.assertEqual(url, "https://messaging-service.co.tz/api/sms/v2/text/single")
        self.assertEqual(json.loads(body), {"from": "SonicPesa", "to": "255712345678",
                                            "text": "SonicPesa: TZS 5,000 came in."})
        self.assertEqual(headers["Authorization"], "Bearer tok-123")

    def test_an_older_account_sends_with_its_login_the_old_way(self):
        self.set_up(token=False)
        self.as_system("kernel.secrets.set", {"name": "nextsms/login", "value": "sonic:pass"})
        with mock.patch.object(client, "post", return_value=taken()) as post, system_context(self.root.id) as ctx:
            client.NextSms().send(ctx, "0712345678", MESSAGE)
        url, body, headers = post.call_args.args
        self.assertEqual(url, "https://messaging-service.co.tz/api/sms/v1/text/single")
        self.assertEqual(headers["Authorization"], "Basic c29uaWM6cGFzcw==")
        self.assertEqual(json.loads(body)["to"], "255712345678")

    def test_test_mode_goes_to_the_test_address_and_needs_a_token(self):
        self.set_up()
        self.as_system("kernel.settings.set", {"key": "nextsms.test_mode", "value": True})
        with system_context(self.root.id) as ctx:
            self.assertEqual(account_for(ctx).path, "/api/sms/v2/test/text/single")

    def test_test_mode_never_sends_the_old_way(self):
        self.set_up(token=False)
        self.as_system("kernel.secrets.set", {"name": "nextsms/login", "value": "sonic:pass"})
        self.as_system("kernel.settings.set", {"key": "nextsms.test_mode", "value": True})
        with system_context(self.root.id) as ctx:
            self.assertIsNone(account_for(ctx))  # API v1 has no test address: never send for real by mistake

    def test_credentials_never_show(self):
        self.set_up()
        with system_context(self.root.id) as ctx:
            self.assertNotIn("tok-123", repr(account_for(ctx)))

    def test_what_nextsms_refuses(self):
        self.set_up()
        provider = client.NextSms()
        cases = [((401, {"message": "Not Authorized, Customer Error"}), NotSetUp),
                 (refused("REJECTED_INVALID_DESTINATION"), AddressGone),
                 (refused("REJECTED_PREFIX_MISSING"), AddressGone),
                 (refused("REJECTED_SOURCE"), NotSetUp),
                 (refused("FAILED_SENDER", group="FAILED"), NotSetUp),
                 (refused("FAILED_NOT_ENOUGH_CREDITS"), RuntimeError),
                 ((500, {}), RuntimeError),
                 ((200, {"unexpected": True}), RuntimeError)]
        for answer, error in cases:
            with self.subTest(answer=answer), mock.patch.object(client, "post", return_value=answer):
                with system_context(self.root.id) as ctx, self.assertRaises(error):
                    provider.send(ctx, "+255712345678", MESSAGE)

    def test_sign_in_codes_go_out_through_it(self):
        self.set_up()
        with mock.patch.object(client, "post", return_value=taken()) as post:
            with self.captureOnCommitCallbacks(execute=True):
                with system_context(self.root.id) as ctx:
                    kernel_send(ctx, Address("sms", "+255712345678"), "notifications.message",
                                {"title": "Your code: 123456"}, sensitive=True)
        self.assertIn("123456", json.loads(post.call_args.args[1])["text"])

    def report(self, payload):
        with system_context(self.root.id) as ctx:
            return routing.receive(ctx, Incoming(name="notifications.nextsms", body=json.dumps(payload).encode(),
                                                 headers={}, query={}))

    def test_delivery_reports_mark_the_message(self):
        self.set_up()
        self.as_system("kernel.secrets.set", {"name": "nextsms/verify_token", "value": "verify-me"})
        p, _token = self.person("Asha")
        Identifier.objects.create(person=p, kind="phone", value="+255712345678", verified_at=timezone.now(),
                                  created_at=timezone.now())
        with mock.patch.object(client, "post", side_effect=[taken(111), taken(222)]):
            with self.captureOnCommitCallbacks(execute=True):
                with system_context(self.root.id) as ctx:
                    [first] = notifications.notify(ctx, [p.id], "payments.received", "Paid", channels=["sms"])
                    [second] = notifications.notify(ctx, [p.id], "payments.received", "Paid again",
                                                    channels=["sms"])
            self.settle()
        self.assertEqual(Dispatch.objects.get(notification_id=first).provider_id, "111")
        self.assertEqual(self.report({"token": "verify-me", "messageId": "111", "status": "DELIVERED", "id": 73}), 200)
        self.assertEqual(self.report({"token": "verify-me", "messageId": "222", "status": "UNDELIVERABLE"}), 200)
        self.assertEqual(self.report({"token": "verify-me", "messageId": "222", "status": "ENROUTE (SENT)"}), 200)
        self.assertEqual(Dispatch.objects.get(notification_id=first).status, "delivered")
        failed = Dispatch.objects.get(notification_id=second)
        self.assertEqual((failed.status, failed.detail), ("failed", "UNDELIVERABLE"))
        self.assertEqual(Notification.objects.get(id=first).delivery.get("sms"), "delivered")

    def test_a_report_without_the_verify_token_is_refused(self):
        self.as_system("kernel.secrets.set", {"name": "nextsms/verify_token", "value": "verify-me"})
        for payload in ({"token": "guess", "messageId": "1", "status": "DELIVERED"}, {"messageId": "1"}, []):
            with self.subTest(payload=payload), self.assertRaises(Forbidden):
                self.report(payload)

    def test_reports_are_refused_until_a_verify_token_is_set(self):
        with self.assertRaises(Forbidden):
            self.report({"token": "", "messageId": "1", "status": "DELIVERED"})

    def test_numbers_and_sender_names(self):
        self.assertEqual(rules.number("+255 712 345 678"), "255712345678")
        self.assertEqual(rules.number("0712345678"), "255712345678")
        self.assertEqual(rules.sender("SonicPesa"), "SonicPesa")
        for bad in ("", "A name that is too long", "Bad<name>"):
            self.assertIsNone(rules.sender(bad))
        self.assertIsNone(rules.report({"token": "t", "messageId": "1", "response": "Yes"}))  # a button reply


class Layers(LayerTests):
    package = "siliconie.nextsms"
