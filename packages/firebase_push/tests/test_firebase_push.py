import base64
import json
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.firebase_push.domain import rules
from siliconie.firebase_push.infrastructure import fcm
from siliconie.notifications.application.routing import catalog
from siliconie.notifications.interface.providers import AddressGone, NotSetUp, Outgoing
from support import ProviderTestCase

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ACCOUNT = {"client_email": "push@example.iam.gserviceaccount.com", "project_id": "bakery",
           "private_key": KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                            serialization.NoEncryption()).decode()}
MESSAGE = Outgoing(channel="push", subject="New answer", body="Juma answered.", text="",
                   data={"id": "1", "link": "/forms/1"})


def unpad(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


class Firebase(ProviderTestCase):
    def test_it_is_found_as_the_push_provider(self):
        self.assertEqual(catalog(), {"push": ["firebase_push"]})

    def test_the_assertion_is_signed_with_the_service_account_key(self):
        token = rules.assertion(rules.account(json.dumps(ACCOUNT)), 1_700_000_000, fcm.signer(ACCOUNT["private_key"]))
        head, body, signature = token.split(".")
        claims = json.loads(unpad(body))
        self.assertEqual((claims["iss"], claims["aud"], claims["exp"] - claims["iat"]),
                         (ACCOUNT["client_email"], rules.TOKEN_URI, 3600))
        KEY.public_key().verify(unpad(signature), f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())

    def test_without_its_secret_it_is_not_set_up(self):
        provider = fcm.FirebasePush()
        with system_context(self.root.id) as ctx:
            self.assertFalse(provider.ready(ctx))
            with self.assertRaises(NotSetUp):
                provider.send(ctx, "token", MESSAGE)
        self.as_system("kernel.secrets.set", {"name": "firebase_push/service_account", "value": "not json"})
        with system_context(self.root.id) as ctx:
            self.assertFalse(provider.ready(ctx))

    def test_it_sends_and_knows_a_forgotten_install(self):
        self.as_system("kernel.secrets.set", {"name": "firebase_push/service_account", "value": json.dumps(ACCOUNT)})
        answers = [(200, {"access_token": "t", "expires_in": 3600}), (200, {"name": "projects/bakery/messages/9"}),
                   (404, {"error": {"status": "NOT_FOUND"}})]
        provider = fcm.FirebasePush()
        with mock.patch.object(fcm, "post", side_effect=answers) as post, system_context(self.root.id) as ctx:
            self.assertTrue(provider.ready(ctx))
            self.assertEqual(provider.send(ctx, "install-1", MESSAGE).provider_id, "projects/bakery/messages/9")
            with self.assertRaises(AddressGone):
                provider.send(ctx, "install-2", MESSAGE)
        sent = json.loads(post.call_args_list[1].args[1])
        self.assertEqual(sent["message"]["token"], "install-1")
        self.assertEqual(sent["message"]["notification"], {"title": "New answer", "body": "Juma answered."})
        self.assertEqual(post.call_count, 3)  # the access token was asked for once


class Layers(LayerTests):
    package = "siliconie.firebase_push"
