import io
import urllib.error
from datetime import datetime, timezone
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.s3_store.domain import rules
from siliconie.s3_store.infrastructure import s3
from siliconie.storage.interface.providers import Missing, NotSetUp
from support import ProviderTestCase

# The example in AWS's own documentation of a query-string signature (Signature Version 4).
EXAMPLE = rules.Account(endpoint="https://s3.amazonaws.com", region="us-east-1", bucket="examplebucket",
                        access_key="AKIAIOSFODNN7EXAMPLE", secret_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                        path_style=False)


class Answer(io.BytesIO):
    def __init__(self, body=b"", headers=None):
        super().__init__(body)
        self.headers = headers or {}


class Signing(ProviderTestCase):
    def test_links_are_signed_as_aws_documents(self):
        url = rules.presign(EXAMPLE, "GET", "test.txt", datetime(2013, 5, 24, tzinfo=timezone.utc), 86400)
        self.assertTrue(url.startswith("https://examplebucket.s3.amazonaws.com/test.txt?"))
        self.assertEqual(parse_qs(urlsplit(url).query)["X-Amz-Signature"],
                         ["aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404"])

    def test_path_style_and_odd_names(self):
        account = rules.Account("http://127.0.0.1:9000", "auto", "files", "key", "secret")
        url = rules.presign(account, "PUT", "a/b c", datetime(2026, 1, 1, tzinfo=timezone.utc), 60,
                            {"response-content-disposition": rules.disposition("Mkate wa ndizi.pdf", False)})
        self.assertTrue(url.startswith("http://127.0.0.1:9000/files/a/b%20c?"))
        self.assertIn("X-Amz-Credential=key%2F20260101%2Fauto%2Fs3%2Faws4_request", url)
        self.assertEqual(rules.disposition("ndizi \"bora\".pdf", True),
                         "inline; filename=\"ndizi _bora_.pdf\"; filename*=UTF-8''ndizi%20%22bora%22.pdf")
        for bad in ("ftp://x", "https://", "https://x/path", ""):
            with self.assertRaises(rules.BadAccount):
                rules.check(rules.Account(bad, "r", "b", "k", "s"))


class Bucket(ProviderTestCase):
    def set_up_bucket(self):
        for key, value in [("endpoint", "https://s3.eu-west-1.amazonaws.com"), ("region", "eu-west-1"),
                           ("bucket", "bakery"), ("access_key", "AKIAEXAMPLE")]:
            self.as_system("kernel.settings.set", {"key": f"s3_store.{key}", "value": value})
        self.as_system("kernel.secrets.set", {"name": "s3_store/secret_key", "value": "very-secret"})

    def test_without_its_settings_it_is_not_set_up(self):
        with system_context(self.root.id) as ctx:
            self.assertFalse(s3.S3Store().ready(ctx))
            with self.assertRaises(NotSetUp):
                s3.S3Store().upload_link(ctx, "k", "text/plain", 1, 60)

    def test_it_talks_to_the_bucket_by_signed_links(self):
        self.set_up_bucket()
        store = s3.S3Store()
        calls = []

        def answer(method, url, body=None, headers=None):
            calls.append((method, urlsplit(url).path, body.read() if body is not None else None, headers))
            if method == "HEAD":
                return Answer(headers={"Content-Length": "5"})
            if method == "GET" and url.split("?")[0].endswith("/gone"):
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return Answer(b"hello")

        with mock.patch.object(s3, "request", side_effect=answer), system_context(self.root.id) as ctx:
            self.assertTrue(store.ready(ctx))
            stored = store.put(ctx, "p/1", io.BytesIO(b"hello"), "text/plain", 5)
            self.assertEqual(stored.size, 5)
            self.assertEqual(store.open(ctx, "p/1").read(), b"hello")
            self.assertEqual(store.size(ctx, "p/1"), 5)
            store.delete(ctx, "p/1")
            with self.assertRaises(Missing):
                store.open(ctx, "gone")
            direct = store.upload_link(ctx, "p/2", "image/png", 10, 600)
            link = store.download_link(ctx, "p/2", "keki.png", "image/png", True, 600)
        self.assertEqual([c[:3] for c in calls[:4]], [("PUT", "/bakery/p/1", b"hello"), ("GET", "/bakery/p/1", None),
                                                      ("HEAD", "/bakery/p/1", None), ("DELETE", "/bakery/p/1", None)])
        self.assertEqual(calls[0][3], {"Content-Type": "text/plain", "Content-Length": "5"})
        self.assertEqual((direct.method, direct.headers), ("PUT", {"Content-Type": "image/png"}))
        self.assertIn("X-Amz-Expires=600", direct.url)
        query = parse_qs(urlsplit(link).query)
        self.assertEqual((query["response-content-type"], query["response-content-disposition"]),
                         (["image/png"], ["inline; filename=\"keki.png\"; filename*=UTF-8''keki.png"]))
        self.assertNotIn("very-secret", link)


class Layers(LayerTests):
    package = "siliconie.s3_store"
