import json
from contextlib import ExitStack

from django.test import TestCase, override_settings
from django.utils import timezone

from siliconie.kernel import ANONYMOUS, registry
from siliconie.kernel.models import AuditRecord, SettingValue
from siliconie.kernel.settings import changed
from siliconie.kernel.testing import GrantAuthorizer, LayerTests, StaticDirectory

from siliconie.http.domain.protocol import language
from siliconie.identity.application.passwords import hash_password
from siliconie.identity.manifest import ANONYMOUS as ANONYMOUS_PERMISSIONS, ME
from siliconie.identity.models import Credential, Identifier
from siliconie.identity.testing import make_person

PASSWORD = "correct horse battery staple"


class HttpTestCase(TestCase):
    """The real kernel and identity behind the HTTP endpoint, with containers and grants kept in memory."""

    def setUp(self):
        super().setUp()
        self.directory = StaticDirectory()
        self.root = self.directory.add("platform")
        self.grants = GrantAuthorizer()
        stack = ExitStack()
        stack.enter_context(registry.use("kernel.container_directory", self.directory))
        stack.enter_context(registry.use("kernel.authorizer", self.grants))
        self.addCleanup(stack.close)
        registry.one("kernel.cache").clear()
        registry.one("kernel.rate_limiter").reset()
        for p in (*ANONYMOUS_PERMISSIONS, *ME, "kernel.capabilities.read"):
            self.grants.grant(ANONYMOUS, p, self.root)

    def post(self, operation, data=None, *, audience="member", container=True, **headers):
        if container is True:
            headers.setdefault("Siliconie-Container", str(self.root.id))
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f"/api/v1/{audience}/{operation}", data=json.dumps(data or {}),
                                    content_type="application/json", headers=headers)

    def person(self, email="asha@example.com"):
        now = timezone.now()
        person = make_person("Asha", created_at=now)
        Identifier.objects.create(person=person, kind="email", value=email, verified_at=now, created_at=now)
        Credential.objects.create(person=person, method="password", data={"hash": hash_password(PASSWORD)},
                                  created_at=now)
        return person

    def sign_in(self, **headers):
        ch = self.post("identity.sign_in.start", {"identifier": "asha@example.com"}, **headers).json()["data"]
        return self.post("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": PASSWORD}, **headers)


class Calls(HttpTestCase):
    def test_an_operation_answers_with_data_and_a_request_id(self):
        r = self.post("kernel.packages.list")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("request_id", body)
        self.assertIn("http", [p["name"] for p in body["data"]["packages"]])
        self.assertEqual(r["Cache-Control"], "no-store")

    def test_the_call_is_audited_as_http(self):
        self.person()
        self.sign_in()
        entry = AuditRecord.objects.filter(operation="identity.sign_in.prove").latest("at")
        self.assertEqual((entry.channel, entry.audience), ("http", "member"))

    def test_errors_have_one_shape_and_status(self):
        r = self.post("nothing.here.at_all")
        self.assertEqual(r.status_code, 404)
        error = r.json()["error"]
        self.assertEqual((error["code"], error["status"]), ("unknown_operation", 404))
        self.assertIn("request_id", error)

    def test_names_must_be_well_formed(self):
        self.assertEqual(self.post("NotAName").status_code, 404)
        self.assertEqual(self.post("kernel.packages.list", audience="Bad-One").status_code, 404)

    def test_only_post_is_accepted(self):
        r = self.client.get("/api/v1/member/kernel.packages.list")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (405, "method_not_allowed"))

    def test_only_json_is_accepted(self):
        r = self.client.post("/api/v1/member/kernel.packages.list", data={"a": "b"},
                             headers={"Siliconie-Container": str(self.root.id)})
        self.assertEqual(r.json()["error"]["code"], "json_required")
        r = self.client.post("/api/v1/member/kernel.packages.list", data="{not json", content_type="application/json",
                             headers={"Siliconie-Container": str(self.root.id)})
        self.assertEqual(r.json()["error"]["code"], "invalid_json")
        r = self.client.post("/api/v1/member/kernel.packages.list", data="[1]", content_type="application/json",
                             headers={"Siliconie-Container": str(self.root.id)})
        self.assertEqual(r.json()["error"]["code"], "object_expected")

    def test_unknown_input_fields_are_refused(self):
        r = self.post("kernel.packages.list", {"surprise": 1})
        self.assertEqual((r.status_code, r.json()["error"]["fields"]), (422, {"surprise": "unknown_field"}))

    def test_a_container_is_required_unless_the_deployment_names_one(self):
        r = self.post("kernel.packages.list", container=False)
        self.assertEqual(r.json()["error"]["code"], "container_required")
        with override_settings(SILICONIE_HTTP={"default_container": str(self.root.id)}):
            self.assertEqual(self.post("kernel.packages.list", container=False).status_code, 200)

    def test_errors_speak_the_callers_language(self):
        r = self.post("kernel.nothing.here", **{"Accept-Language": "sw-TZ, en;q=0.5"})
        self.assertEqual(r.json()["error"]["message"], "Operesheni hii haipo.")
        r = self.post("kernel.nothing.here", **{"Accept-Language": "fr"})
        self.assertEqual(r.json()["error"]["message"], "No such operation.")


class Sessions(HttpTestCase):
    def setUp(self):
        super().setUp()
        self.asha = self.person()

    def test_programs_get_the_token_in_the_body(self):
        r = self.sign_in()
        token = r.json()["data"]["token"]
        self.assertNotIn("siliconie_session", r.cookies)
        me = self.post("identity.me.show", Authorization=f"Bearer {token}")
        self.assertEqual(me.json()["data"]["id"], str(self.asha.id))

    def test_browsers_get_an_httponly_cookie_and_never_see_the_token(self):
        r = self.sign_in(**{"Siliconie-Session": "cookie"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("token", r.json()["data"])
        session, csrf = r.cookies["siliconie_session"], r.cookies["siliconie_csrf"]
        self.assertTrue(session["httponly"])
        self.assertFalse(csrf["httponly"])
        self.assertTrue(session["secure"])
        self.assertEqual(session["samesite"], "Strict")

    def test_signing_up_without_a_code_signs_a_browser_in_with_a_cookie(self):
        for key in ("identity.signup.open", "identity.signup.verify"):
            SettingValue.objects.create(container_id=self.root.id, key=key, value=key.endswith("open"),
                                        updated_at=timezone.now())
            changed(key)
        r = self.post("identity.sign_up.register", {"identifier": "neema@example.com", "display_name": "Neema",
                                                    "password": "Neema-ana-duka-7Q2"}, **{"Siliconie-Session": "cookie"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertNotIn("token", r.json()["data"])
        self.assertTrue(r.cookies["siliconie_session"]["httponly"])
        csrf = r.cookies["siliconie_csrf"].value
        me = self.post("identity.me.show", **{"Siliconie-CSRF": csrf, "Siliconie-Session": "cookie"})
        self.assertEqual(me.json()["data"]["display_name"], "Neema")

    def test_the_cookie_works_only_with_the_csrf_header(self):
        r = self.sign_in(**{"Siliconie-Session": "cookie"})
        csrf = r.cookies["siliconie_csrf"].value
        refused = self.post("identity.me.show")
        self.assertEqual((refused.status_code, refused.json()["error"]["code"]), (403, "csrf_failed"))
        wrong = self.post("identity.me.show", **{"Siliconie-CSRF": "guess"})
        self.assertEqual(wrong.status_code, 403)
        me = self.post("identity.me.show", **{"Siliconie-CSRF": csrf})
        self.assertEqual(me.json()["data"]["id"], str(self.asha.id))

    def test_signing_out_clears_the_cookies(self):
        r = self.sign_in(**{"Siliconie-Session": "cookie"})
        csrf = r.cookies["siliconie_csrf"].value
        out = self.post("identity.session.end", **{"Siliconie-CSRF": csrf, "Siliconie-Session": "cookie"})
        self.assertEqual(out.status_code, 200)
        self.assertEqual(out.cookies["siliconie_session"].value, "")
        self.assertEqual(out.cookies["siliconie_csrf"].value, "")

    def test_a_dead_session_cookie_is_cleared(self):
        r = self.sign_in(**{"Siliconie-Session": "cookie"})
        csrf = r.cookies["siliconie_csrf"].value
        self.client.cookies["siliconie_session"] = "not-a-real-session"
        dead = self.post("identity.me.show", **{"Siliconie-CSRF": csrf})
        self.assertEqual(dead.status_code, 401)
        self.assertEqual(dead.cookies["siliconie_session"].value, "")

    def test_an_authorization_header_wins_over_the_cookie(self):
        self.sign_in(**{"Siliconie-Session": "cookie"})
        r = self.post("identity.me.show", Authorization="Bearer nope")
        self.assertEqual(r.json()["error"]["code"], "invalid_session")


class Languages(TestCase):
    def test_accept_language(self):
        offered = ("en", "sw")
        self.assertEqual(language("", offered, "en"), "en")
        self.assertEqual(language("sw", offered, "en"), "sw")
        self.assertEqual(language("sw-TZ", offered, "en"), "sw")
        self.assertEqual(language("fr, sw;q=0.4, en;q=0.9", offered, "en"), "en")
        self.assertEqual(language("sw;q=0, en", offered, "en"), "en")
        self.assertEqual(language("sw;q=bad", offered, "en"), "en")


class HttpLayers(LayerTests):
    package = "siliconie.http"


class Hooks(HttpTestCase):
    """Requests outside services send to /hooks/<name> reach the package that takes them, as they came."""

    def test_a_hook_reaches_its_receiver(self):
        from siliconie.kernel import Inbound

        got = []

        class Receiver(Inbound):
            prefix = "sample"
            plugin = "sample"

            def receive(self, ctx, incoming):
                got.append((incoming.name, incoming.body, incoming.headers.get("x-signature"),
                            incoming.query.get("id"), ctx.actor.system, ctx.container.id))
                return 202

        with registry.use("kernel.inbound", Receiver()), override_settings(
                SILICONIE_HTTP={"default_container": str(self.root.id)}):
            answer = self.client.post("/api/v1/hooks/sample.sms?id=7", data=b"delivered",
                                      content_type="text/plain", headers={"X-Signature": "abc"})
            self.assertEqual(answer.status_code, 202)
            self.assertEqual(got, [("sample.sms", b"delivered", "abc", "7", True, self.root.id)])
            self.assertEqual(self.client.post("/api/v1/hooks/other").status_code, 404)  # nobody takes it
            self.assertEqual(self.client.post("/api/v1/hooks/Bad..Name").status_code, 404)
            self.assertEqual(self.client.get("/api/v1/hooks/sample").status_code, 405)


class Files(HttpTestCase):
    """File bytes at /files/<name>/<token> go to and come from the package that hands out the token."""

    def test_bytes_go_up_and_come_down(self):
        import io

        from siliconie.kernel import Download, Transfer

        kept = {}

        class Keeper(Transfer):
            prefix = "sample"
            plugin = "sample"

            def receive(self, upload):
                if upload.token != "t" * 20:
                    return 403
                kept["bytes"] = upload.stream.read()
                kept["meta"] = (upload.length, upload.content_type)
                return 204

            def send(self, name, token):
                if token != "t" * 20:
                    return None
                return Download(io.BytesIO(kept["bytes"]), "text/html", len(kept["bytes"]), "note.html")

        url = "/api/v1/files/sample/" + "t" * 20
        with registry.use("kernel.transfer", Keeper()):
            self.assertEqual(self.client.put(url, data=b"<b>hi</b>", content_type="text/html").status_code, 204)
            self.assertEqual(kept["meta"], (9, "text/html"))
            answer = self.client.get(url)
            self.assertEqual((answer.status_code, b"".join(answer.streaming_content)), (200, b"<b>hi</b>"))
            self.assertIn("attachment", answer["Content-Disposition"])  # not inline: it could run script
            self.assertIn("sandbox", answer["Content-Security-Policy"])
            self.assertEqual(answer["X-Content-Type-Options"], "nosniff")
            self.assertEqual(self.client.get("/api/v1/files/sample/" + "x" * 20).status_code, 404)
            self.assertEqual(self.client.put("/api/v1/files/sample/" + "x" * 20, data=b"").status_code, 403)
            self.assertEqual(self.client.get("/api/v1/files/other/" + "t" * 20).status_code, 404)
            self.assertEqual(self.client.get("/api/v1/files/sample/short").status_code, 404)
            self.assertEqual(self.client.delete(url).status_code, 405)
