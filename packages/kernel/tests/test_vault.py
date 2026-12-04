import base64
from datetime import timedelta

from django.db import connection
from django.test import override_settings
from django.utils import timezone

from siliconie.kernel import ConfigurationError, Invalid, registry
from siliconie.kernel.models import SecretValue, SigningKey
from siliconie.kernel.testing import KernelTestCase
from siliconie.kernel.vault import seal, sign, unseal, verify

VALUE = "sk_live_do-not-leak-7f3a9c"
TEST_KEY = base64.urlsafe_b64encode(b"siliconie-tests-only-master-key!").decode()
NEW_KEY = base64.urlsafe_b64encode(b"siliconie-tests-only-rotated-key").decode()


class Secrets(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.platform = self.directory.add("platform")
        self.org = self.directory.add("organisation", parent=self.platform)
        self.token, self.actor = self.auth.issue()
        for c in (self.platform, self.org):
            self.grants.grant(self.actor, "kernel.secrets.change", c)
            self.grants.grant(self.actor, "kernel.secrets.read", c)

    def put(self, container, name="payrails/mpesa", value=VALUE, key=""):
        return self.call("kernel.secrets.set", {"name": name, "value": value}, token=self.token,
                         container=container, key=key).data

    def test_the_value_is_never_returned(self):
        out = self.put(self.org)
        self.assertNotIn(VALUE, str(out))
        listed = self.call("kernel.secrets.list", token=self.token, container=self.org).data
        self.assertEqual([r["name"] for r in listed], ["payrails/mpesa"])
        self.assertNotIn(VALUE, str(listed))

    def test_the_value_is_encrypted_at_rest_and_never_recorded(self):
        self.put(self.org, key="once")
        dumps = []
        with connection.cursor() as cursor:
            for table in ("siliconie_secret", "siliconie_audit", "siliconie_outbox", "siliconie_idempotency"):
                cursor.execute(f"SELECT t::text FROM {table} t")
                dumps.extend(r[0] for r in cursor.fetchall())
        self.assertTrue(dumps)
        self.assertFalse([d for d in dumps if VALUE in d])

    def test_code_reads_the_nearest_value(self):
        team = self.directory.add("team", parent=self.org, isolating=False)
        self.put(self.platform, value="platform-key")
        self.assertEqual(self._ctx(team).secret("secret://payrails/mpesa"), "platform-key")
        self.put(self.org, value="org-key")
        self.assertEqual(self._ctx(team).secret("payrails/mpesa"), "org-key")
        self.assertIsNone(self._ctx(team).secret("payrails/other"))

    def test_a_sealed_value_does_not_open_elsewhere(self):
        self.put(self.org)
        row = SecretValue.objects.get()
        SecretValue.objects.create(container_id=self.platform.id, name=row.name, sealed=row.sealed,
                                   updated_at=timezone.now())
        with self.assertRaises(ValueError):
            self._ctx(self.platform).secret("payrails/mpesa")

    def test_names_are_checked(self):
        with self.assertRaises(Invalid):
            self.put(self.org, name="no-package")

    def test_delete(self):
        self.put(self.org)
        self.call("kernel.secrets.delete", {"name": "payrails/mpesa"}, token=self.token, container=self.org)
        self.assertIsNone(self._ctx(self.org).secret("payrails/mpesa"))

    def test_master_key_rotation(self):
        self.put(self.org)
        with override_settings(SILICONIE={"master_keys": [NEW_KEY, TEST_KEY]}):
            self.assertEqual(self._ctx(self.org).secret("payrails/mpesa"), VALUE)
            self.assertEqual(registry.one("kernel.secret_store").reseal(), 1)
        with override_settings(SILICONIE={"master_keys": [NEW_KEY]}):
            self.assertEqual(self._ctx(self.org).secret("payrails/mpesa"), VALUE)

    def test_no_master_key_means_no_secrets(self):
        with override_settings(SILICONIE={}):
            with self.assertRaises(ConfigurationError):
                seal(b"x", "here")

    def test_seal_is_bound_to_its_context(self):
        token = seal(b"hello", "here")
        self.assertEqual(unseal(token, "here"), b"hello")
        with self.assertRaises(ValueError):
            unseal(token, "there")

    def _ctx(self, container):
        from siliconie.kernel import Context, new_id

        return Context(actor=self.actor, container=container, request_id=new_id(), now=timezone.now())


class Signing(KernelTestCase):
    def test_sign_and_verify(self):
        sig = sign("sample.links", b"payload")
        self.assertTrue(verify("sample.links", b"payload", sig))
        self.assertFalse(verify("sample.links", b"payload!", sig))
        self.assertFalse(verify("sample.other", b"payload", sig))
        self.assertFalse(verify("sample.links", b"payload", "nonsense"))

    def test_rotation_keeps_old_signatures_valid_for_the_grace_period(self):
        keys = registry.one("kernel.signing_keys")
        old = sign("sample.links", b"p")
        keys.rotate("sample.links", grace=timedelta(days=1))
        new = sign("sample.links", b"p")
        self.assertNotEqual(old.split(".")[0], new.split(".")[0])
        self.assertTrue(verify("sample.links", b"p", old))
        SigningKey.objects.filter(retired_at__isnull=False).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertFalse(verify("sample.links", b"p", old))
        self.assertTrue(verify("sample.links", b"p", new))

    def test_key_material_is_sealed(self):
        sign("sample.links", b"p")
        self.assertTrue(SigningKey.objects.get().sealed.startswith("v1."))

    def test_purposes_are_checked(self):
        with self.assertRaises(ValueError):
            sign("nopackage", b"p")
