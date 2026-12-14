import base64
import json
import time
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, Unauthenticated, registry
from siliconie.kernel.models import AuditRecord, OutboxEvent, SettingValue
from siliconie.kernel.settings import changed

from siliconie.identity.application.settings_types import OidcProviders
from siliconie.identity.domain.oidc import challenge_for
from siliconie.identity.infrastructure.oidc import HttpOidcClient
from siliconie.identity.models import Identifier, Link, Person
from siliconie.actor.interface import api as actors
from support import IdentityTestCase

ISSUER = "https://id.example.com"
REDIRECT = "https://app.example.com/signed-in"
CLIENT_SECRET = "client secret for tests only"


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64int(n):
    return b64(n.to_bytes((n.bit_length() + 7) // 8, "big"))


class FakeProvider(HttpOidcClient):
    """A provider in memory. Signatures are checked by the real client code."""

    plugin = "fake"

    def __init__(self):
        self.keys = {"k1": rsa.generate_private_key(public_exponent=65537, key_size=2048)}
        self.published = ["k1"]
        self.claims, self.challenge, self.forms, self.fetched = {}, "", [], []
        self.sign_with, self.header = "k1", {}

    def jwks(self):
        keys = []
        for kid in self.published:
            numbers = self.keys[kid].public_key().public_numbers()
            keys.append({"kty": "RSA", "kid": kid, "use": "sig", "alg": "RS256", "n": b64int(numbers.n),
                         "e": b64int(numbers.e)})
        return {"keys": keys}

    def get_json(self, url):
        self.fetched.append(url)
        if url == ISSUER + "/.well-known/openid-configuration":
            return {"issuer": ISSUER, "authorization_endpoint": ISSUER + "/authorize",
                    "token_endpoint": ISSUER + "/token", "jwks_uri": ISSUER + "/jwks"}
        assert url == ISSUER + "/jwks"
        return self.jwks()

    def sign(self, claims):
        header = {"alg": "RS256", "kid": self.sign_with, **self.header}
        data = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(claims).encode())}".encode()
        if header["alg"] == "none":
            return data.decode() + "."
        signature = self.keys[self.sign_with].sign(data, padding.PKCS1v15(), hashes.SHA256())
        return f"{data.decode()}.{b64(signature)}"

    def post_form(self, url, form, headers):
        self.forms.append(form)
        assert url == ISSUER + "/token"
        assert challenge_for(form["code_verifier"]) == self.challenge
        return {"access_token": "unused", "id_token": self.sign(self.claims)}


class OidcTestCase(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.fake = FakeProvider()
        stack_cm = registry.use("identity.oidc_client", self.fake)
        stack_cm.__enter__()
        self.addCleanup(stack_cm.__exit__, None, None, None)
        SettingValue.objects.create(container_id=self.root.id, key="identity.oidc.providers", updated_at=timezone.now(),
                                    value=[{"name": "example", "label": "Example", "issuer": ISSUER,
                                            "client_id": "client-1", "secret": "secret://identity/oidc/example",
                                            "redirect_uris": [REDIRECT]}])
        changed("identity.oidc.providers")
        registry.one("kernel.secret_store").put(self.root.id, "identity/oidc/example", CLIENT_SECRET, None)

    def open_signup(self):
        SettingValue.objects.create(container_id=self.org.id, key="identity.signup.open", value=True,
                                    updated_at=timezone.now())
        changed("identity.signup.open")

    def authorize(self, op="identity.oidc.start", token=None, sub="google-1", email="asha@example.com", **extra):
        out = self.call(op, {"provider": "example", "redirect_uri": REDIRECT}, token=token)
        query = parse_qs(urlsplit(out["url"]).query)
        self.fake.challenge = query["code_challenge"][0]
        now = int(time.time())
        self.fake.claims = {"iss": ISSUER, "aud": "client-1", "sub": sub, "nonce": query["nonce"][0],
                            "iat": now, "exp": now + 300, "email": email, "email_verified": True, "name": "Asha",
                            **extra}
        return out, query

    def sign_in_with_provider(self, **claims):
        out, _query = self.authorize(**claims)
        return self.call("identity.oidc.finish", {"state": out["state"], "code": "the-code"})


class SigningIn(OidcTestCase):
    def test_the_authorization_url(self):
        self.assertEqual(self.call("identity.oidc.providers"), [{"name": "example", "label": "Example"}])
        out, query = self.authorize()
        self.assertTrue(out["url"].startswith(ISSUER + "/authorize?"))
        self.assertEqual((query["client_id"][0], query["redirect_uri"][0], query["code_challenge_method"][0],
                          query["scope"][0], query["state"][0]),
                         ("client-1", REDIRECT, "S256", "openid email profile", out["state"]))

    def test_signing_up_then_signing_in_again(self):
        self.open_signup()
        first = self.sign_in_with_provider()
        self.assertEqual((first["status"], first["assurance"]), ("signed_in", 1))
        person = Person.objects.get()
        self.assertEqual((actors.actor(person.id).display_name, Identifier.objects.get().value),
                         ("Asha", "asha@example.com"))
        self.assertEqual(self.fake.forms[0]["client_secret"], CLIENT_SECRET)
        again = self.sign_in_with_provider()
        me = self.call("identity.me.show", token=again["token"])
        self.assertEqual(me["id"], str(person.id))
        self.assertEqual(Link.objects.count(), 1)

    def test_an_unverified_email_is_not_kept(self):
        self.open_signup()
        self.sign_in_with_provider(email_verified=False)
        self.assertFalse(Identifier.objects.exists())

    def test_sign_up_closed(self):
        with self.assertRaises(Forbidden) as caught:
            self.sign_in_with_provider()
        self.assertEqual(caught.exception.code, "signup_closed")

    def test_an_address_alone_never_joins_an_account(self):
        self.open_signup()
        self.person()
        with self.assertRaises(Conflict) as caught:
            self.sign_in_with_provider()
        self.assertEqual(caught.exception.code, "link_required")
        self.assertFalse(Link.objects.exists())

    def test_a_second_factor_still_applies(self):
        from siliconie.identity.domain import totp

        self.open_signup()
        token = self.sign_in_with_provider()["token"]
        secret = self.call("identity.second_factor.enroll", {"method": "totp"}, token=token)["secret"]
        self.call("identity.second_factor.confirm",
                  {"method": "totp", "code": totp.code_at(secret, int(time.time() // 30) - 1)}, token=token)
        out = self.sign_in_with_provider()
        self.assertEqual(out["status"], "second_factor")
        self.call("identity.sign_in.method", {"challenge": out["challenge"], "method": "totp"})
        done = self.call("identity.sign_in.prove", {"challenge": out["challenge"],
                                                    "proof": totp.code_at(secret, int(time.time() // 30))})
        self.assertEqual(done["assurance"], 2)

    def test_rotated_keys_are_fetched_again(self):
        self.open_signup()
        self.sign_in_with_provider()
        self.fake.keys["k2"] = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.fake.published, self.fake.sign_with = ["k2"], "k2"
        self.assertEqual(self.sign_in_with_provider()["status"], "signed_in")

    def test_nothing_secret_is_recorded(self):
        self.open_signup()
        out = self.sign_in_with_provider()
        recorded = str(list(AuditRecord.objects.values())) + str(list(OutboxEvent.objects.values()))
        for secret in (CLIENT_SECRET, out["token"], self.fake.forms[0]["code_verifier"], "asha@example.com"):
            self.assertNotIn(secret, recorded)


class Refusals(OidcTestCase):
    def setUp(self):
        super().setUp()
        self.open_signup()

    def refused(self, **claims):
        with self.assertRaises(Unauthenticated) as caught:
            self.sign_in_with_provider(**claims)
        self.assertEqual(caught.exception.code, "proof_failed")
        self.assertFalse(Person.objects.exists())

    def test_wrong_claims(self):
        now = int(time.time())
        for bad in ({"iss": "https://evil.example.com"}, {"aud": "another-client"},
                    {"aud": ["client-1", "other"]}, {"exp": now - 600}, {"iat": now + 600}, {"nonce": "guessed"},
                    {"sub": ""}):
            with self.subTest(bad=bad):
                self.refused(**bad)

    def test_bad_signatures(self):
        self.fake.keys["rogue"] = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.fake.sign_with = "rogue"
        self.fake.header = {"kid": "k1"}  # claims to be signed by the published key
        self.refused()
        self.fake.sign_with, self.fake.header = "k1", {"alg": "none"}
        self.refused()
        self.fake.header = {"alg": "HS256"}
        self.refused()

    def test_the_state_must_match(self):
        out, _query = self.authorize()
        challenge = out["state"].split(".")[0]
        with self.assertRaises(Unauthenticated):
            self.call("identity.oidc.finish", {"state": f"{challenge}.guessed", "code": "c"})
        self.call("identity.oidc.finish", {"state": out["state"], "code": "c"})
        with self.assertRaises(Invalid):
            self.call("identity.oidc.finish", {"state": out["state"], "code": "c"})  # used once
        with self.assertRaises(Invalid):
            self.call("identity.oidc.finish", {"state": "not-a-state", "code": "c"})

    def test_only_listed_redirects_and_providers(self):
        with self.assertRaises(Invalid) as caught:
            self.call("identity.oidc.start", {"provider": "example", "redirect_uri": "https://evil.example.com/"})
        self.assertEqual(caught.exception.fields, {"redirect_uri": "not_allowed"})
        with self.assertRaises(Invalid):
            self.call("identity.oidc.start", {"provider": "other", "redirect_uri": REDIRECT})

    def test_provider_settings_are_checked(self):
        setting = OidcProviders("oidc.providers")
        good = {"name": "x", "issuer": ISSUER, "client_id": "c", "secret": "secret://identity/x",
                "redirect_uris": [REDIRECT]}
        self.assertEqual(setting.clean([{**good, "name": "ok_name"}])[0]["name"], "ok_name")
        for bad, code in (({**good, "name": "ok", "issuer": "http://id.example.com"}, "issuer_must_be_https"),
                          ({**good, "name": "ok", "secret": "plain"}, "client_expected"),
                          ({**good, "name": "ok", "redirect_uris": ["http://evil.example.com"]},
                           "invalid_redirect_uri")):
            with self.assertRaises(ValueError) as caught:
                setting.clean([bad])
            self.assertEqual(str(caught.exception), code)


class Linking(OidcTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.person()
        self.token = self.sign_in()["token"]

    def link(self, sub="google-1"):
        out, _query = self.authorize("identity.oidc.link", token=self.token, sub=sub)
        return self.call("identity.oidc.link.finish", {"state": out["state"], "code": "c"}, token=self.token)

    def test_linking_then_signing_in_with_the_provider(self):
        linked = self.link()
        self.assertEqual(linked["provider"], "example")
        out = self.sign_in_with_provider()
        self.assertEqual(self.call("identity.me.show", token=out["token"])["id"], str(self.p.id))
        self.assertEqual(len(self.call("identity.oidc.links", token=self.token)), 1)

    def test_a_provider_account_links_to_one_person(self):
        self.link()
        self.person("other@example.com")
        self.token = self.sign_in("other@example.com")["token"]
        with self.assertRaises(Conflict) as caught:
            self.link()
        self.assertEqual(caught.exception.code, "linked_elsewhere")

    def test_the_last_way_in_stays(self):
        link = self.link()
        self.call("identity.oidc.unlink", {"id": link["id"]}, token=self.token)  # the password remains
        link = self.link()
        from siliconie.identity.models import Credential

        Credential.objects.filter(method="password").delete()
        with self.assertRaises(Conflict) as caught:
            self.call("identity.oidc.unlink", {"id": link["id"]}, token=self.token)
        self.assertEqual(caught.exception.code, "last_method")

    def test_closing_removes_links(self):
        self.link()
        self.call("identity.account.close", token=self.token)
        self.assertFalse(Link.objects.exists())
