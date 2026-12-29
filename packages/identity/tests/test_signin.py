import time
from datetime import timedelta

from django.core import mail
from django.utils import timezone

from siliconie.kernel import Forbidden, Invalid, Limited, Unauthenticated
from siliconie.kernel.models import AuditRecord, OutboxEvent

from siliconie.identity.domain import totp
from siliconie.identity.models import Credential, Session
from support import PASSWORD, IdentityTestCase


class SignIn(IdentityTestCase):
    def test_a_password_gives_a_session(self):
        person = self.person()
        out = self.sign_in()
        self.assertEqual((out["status"], out["assurance"], out["needs"]), ("signed_in", 1, ""))
        me = self.call("identity.me.show", token=out["token"])
        self.assertEqual(me["id"], str(person.id))

    def test_unknown_and_known_identifiers_look_the_same(self):
        self.person()
        known = self.call("identity.sign_in.start", {"identifier": "asha@example.com"})
        unknown = self.call("identity.sign_in.start", {"identifier": "nobody@example.com"})
        self.assertEqual(set(known), set(unknown))
        for ch in (known, unknown):
            with self.assertRaises(Unauthenticated) as caught:
                self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": "wrong password!"})
            self.assertEqual(caught.exception.code, "proof_failed")

    def test_codes_go_only_to_known_identifiers_but_the_answer_is_the_same(self):
        self.person()
        a = self.call("identity.sign_in.start", {"identifier": "asha@example.com", "method": "email_code"})
        b = self.call("identity.sign_in.start", {"identifier": "nobody@example.com", "method": "email_code"})
        self.assertEqual((a["sent"], b["sent"]), ("email", "email"))
        self.assertEqual([m.to for m in mail.outbox], [["asha@example.com"]])
        out = self.call("identity.sign_in.prove", {"challenge": a["challenge"], "proof": self.last_code()})
        self.assertEqual(out["status"], "signed_in")

    def test_a_challenge_dies_after_too_many_attempts(self):
        self.person()
        ch = self.call("identity.sign_in.start", {"identifier": "asha@example.com"})
        for _ in range(5):
            with self.assertRaises(Unauthenticated):
                self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": "nope nope nope"})
        with self.assertRaises(Limited):
            self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": PASSWORD})

    def test_a_challenge_works_once(self):
        self.person()
        ch = self.call("identity.sign_in.start", {"identifier": "asha@example.com"})
        self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": PASSWORD})
        with self.assertRaises(Invalid):
            self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": PASSWORD})

    def test_methods_not_offered_are_refused(self):
        with self.assertRaises(Invalid):
            self.call("identity.sign_in.start", {"identifier": "asha@example.com", "method": "totp"})
        with self.assertRaises(Invalid):
            self.call("identity.sign_in.start", {"identifier": "asha@example.com", "method": "sms_code"})

    def test_nothing_secret_is_stored_or_recorded(self):
        self.person()
        out = self.sign_in()
        session = Session.objects.get()
        self.assertNotEqual(session.token_hash, out["token"])
        self.assertNotIn(PASSWORD, str(Credential.objects.get().data))
        recorded = str(list(AuditRecord.objects.values())) + str(list(OutboxEvent.objects.values()))
        for secret in (out["token"], PASSWORD, "asha@example.com"):
            self.assertNotIn(secret, recorded)
        self.assertTrue(AuditRecord.objects.filter(operation="identity.sign_in.prove", outcome="ok").exists())

    def test_failed_attempts_are_audited(self):
        self.person()
        ch = self.call("identity.sign_in.start", {"identifier": "asha@example.com"})
        with self.assertRaises(Unauthenticated):
            self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": "wrong password!"})
        entry = AuditRecord.objects.get(operation="identity.sign_in.prove")
        self.assertEqual((entry.outcome, entry.code), ("refused", "proof_failed"))


class Sessions(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.person()
        self.token = self.sign_in()["token"]

    def test_signing_out_ends_the_session(self):
        self.call("identity.session.end", token=self.token)
        with self.assertRaises(Unauthenticated) as caught:
            self.call("identity.me.show", token=self.token)
        self.assertEqual(caught.exception.code, "invalid_session")

    def test_expired_and_idle_sessions_are_refused(self):
        Session.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token=self.token)
        token = self.sign_in()["token"]
        Session.objects.filter(ended_at__isnull=True, expires_at__gt=timezone.now()).update(
            last_seen_at=timezone.now() - timedelta(days=8))
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token=token)

    def test_an_unknown_token_is_refused_not_anonymous(self):
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token="made-up")

    def test_changing_the_password_ends_other_sessions(self):
        other = self.sign_in()["token"]
        self.call("identity.password.change", {"current_password": PASSWORD, "new_password": "a brand new passphrase"},
                  token=self.token)
        self.call("identity.me.show", token=self.token)
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token=other)
        self.assertEqual(self.sign_in(password="a brand new passphrase")["status"], "signed_in")

    def test_people_see_and_end_their_sessions(self):
        other = self.sign_in()["token"]
        listed = self.call("identity.sessions.list", token=self.token)
        self.assertEqual(sorted(s["current"] for s in listed), [False, True])
        target = next(s["id"] for s in listed if not s["current"])
        self.call("identity.sessions.end", {"id": target}, token=self.token)
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token=other)

    def test_profile_updates(self):
        me = self.call("identity.me.update", {"display_name": "Asha K", "time_zone": "Africa/Dar_es_Salaam"},
                       token=self.token)
        self.assertEqual((me["display_name"], me["time_zone"]), ("Asha K", "Africa/Dar_es_Salaam"))
        with self.assertRaises(Invalid):
            self.call("identity.me.update", {"time_zone": "Mars/Base"}, token=self.token)


class SecondFactor(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.person()
        self.token = self.sign_in()["token"]
        enrolled = self.call("identity.second_factor.enroll", {"method": "totp"}, token=self.token)
        self.secret = enrolled["secret"]
        self.assertIn("issuer=Siliconie", enrolled["uri"])
        out = self.call("identity.second_factor.confirm",
                        {"method": "totp", "code": totp.code_at(self.secret, int(time.time() // 30) - 1)},
                        token=self.token)
        self.recovery = out["recovery_codes"]

    def code(self):
        return totp.code_at(self.secret, int(time.time() // 30))

    def test_sign_in_then_needs_the_second_factor(self):
        out = self.sign_in()
        self.assertEqual(out["status"], "second_factor")
        self.assertEqual(out["methods"], ["totp", "email_code", "recovery_code"])
        self.call("identity.sign_in.method", {"challenge": out["challenge"], "method": "totp"})
        done = self.call("identity.sign_in.prove", {"challenge": out["challenge"], "proof": self.code()})
        self.assertEqual((done["status"], done["assurance"]), ("signed_in", 2))

    def test_an_authenticator_code_works_once(self):
        first = self.sign_in()
        self.call("identity.sign_in.method", {"challenge": first["challenge"], "method": "totp"})
        self.call("identity.sign_in.prove", {"challenge": first["challenge"], "proof": self.code()})
        again = self.sign_in()
        self.call("identity.sign_in.method", {"challenge": again["challenge"], "method": "totp"})
        with self.assertRaises(Unauthenticated):
            self.call("identity.sign_in.prove", {"challenge": again["challenge"], "proof": self.code()})

    def test_a_recovery_code_works_once(self):
        for expected in ("signed_in", None):
            out = self.sign_in()
            self.call("identity.sign_in.method", {"challenge": out["challenge"], "method": "recovery_code"})
            if expected:
                done = self.call("identity.sign_in.prove", {"challenge": out["challenge"], "proof": self.recovery[0]})
                self.assertEqual(done["assurance"], 2)
            else:
                with self.assertRaises(Unauthenticated):
                    self.call("identity.sign_in.prove", {"challenge": out["challenge"], "proof": self.recovery[0]})

    def test_each_person_chooses_two_step_and_how_long_a_sign_in_lasts(self):
        import support

        self.grants.grant(support.ANONYMOUS, "kernel.settings.mine", self.org)

        def mine(value, key="identity.two_step", token=None):
            return self.call("kernel.settings.set_mine", {"key": key, "value": value}, token=token or self.token)

        # A one-factor session cannot turn two-step down while an authenticator is linked.
        with self.assertRaises(Forbidden):
            mine("off")
        ch = self.call("identity.session.step_up", {"method": "totp"}, token=self.token)
        self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": self.code()})
        self.assertEqual(mine("off")["value"], "off")
        out = self.sign_in()  # no second step any more
        self.assertEqual((out["status"], out["assurance"]), ("signed_in", 1))
        shown = self.call("identity.me.show", token=out["token"])["security"]
        self.assertEqual((shown["two_step"], shown["authenticator"], shown["lock"], shown["asked"]),
                         (False, True, "now", False))
        # How long a sign-in lasts is theirs too, within the platform's lifetime.
        mine("1d", key="identity.stay")
        mine("30m", key="identity.lock")
        out = self.sign_in()
        session = Session.objects.get(token_hash__isnull=False, id=out["session"])
        self.assertLessEqual(session.expires_at - timezone.now(), timedelta(days=1))
        self.assertEqual(session.idle_seconds, 86400)
        self.assertEqual(self.call("identity.me.show", token=out["token"])["security"]["lock"], "30m")
        # Turning it on again asks for the second step at the next sign-in.
        mine("on")
        self.assertEqual(self.sign_in()["status"], "second_factor")

    def test_two_step_on_needs_an_authenticator(self):
        import support

        self.grants.grant(support.ANONYMOUS, "kernel.settings.mine", self.org)
        self.person(email="juma@example.com")
        token = self.sign_in(email="juma@example.com")["token"]
        with self.assertRaises(Invalid):
            self.call("kernel.settings.set_mine", {"key": "identity.two_step", "value": "on"}, token=token)
        self.call("kernel.settings.set_mine", {"key": "identity.two_step", "value": "off"}, token=token)

    def test_the_secret_is_sealed(self):
        data = Credential.objects.get(method="totp").data
        self.assertNotIn(self.secret, str(data))


class Audiences(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.person()
        from siliconie.kernel import ActorRef

        self.actor = ActorRef(self.p.id, "person")
        self.grants.grant(self.actor, "identity.person.read", self.root)

    def test_the_platform_interface_needs_two_factors(self):
        token = self.sign_in()["token"]  # one factor, through the member interface
        with self.assertRaises(Forbidden) as caught:
            self.call("identity.person.show", {"id": str(self.p.id)}, token=token, audience="platform",
                      container=self.root)
        self.assertEqual(caught.exception.code, "second_factor_required")

    def test_signing_in_to_the_platform_asks_for_a_second_factor(self):
        out = self.sign_in(audience="platform")
        self.assertEqual((out["status"], out["methods"]), ("second_factor", ["email_code"]))
        self.call("identity.sign_in.method", {"challenge": out["challenge"], "method": "email_code"},
                  audience="platform")
        done = self.call("identity.sign_in.prove", {"challenge": out["challenge"], "proof": self.last_code()},
                         audience="platform")
        self.assertEqual(done["assurance"], 2)
        self.call("identity.person.show", {"id": str(self.p.id)}, token=done["token"], audience="platform",
                  container=self.root)

    def test_with_no_second_factor_the_platform_session_says_so(self):
        from siliconie.identity.models import Identifier

        Identifier.objects.update(kind="phone", value="+255712345678")
        ch = self.call("identity.sign_in.start", {"identifier": "+255712345678"}, audience="platform")
        out = self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": PASSWORD},
                        audience="platform")
        self.assertEqual((out["assurance"], out["needs"]), (1, "second_factor_enrollment"))

    def test_stepping_up_raises_the_same_session(self):
        token = self.sign_in()["token"]
        secret = self.call("identity.second_factor.enroll", {"method": "totp"}, token=token)["secret"]
        self.call("identity.second_factor.confirm",
                  {"method": "totp", "code": totp.code_at(secret, int(time.time() // 30) - 1)}, token=token)
        ch = self.call("identity.session.step_up", {"method": "totp"}, token=token, audience="platform",
                       container=self.root)
        self.call("identity.sign_in.prove", {"challenge": ch["challenge"],
                                             "proof": totp.code_at(secret, int(time.time() // 30))},
                  audience="platform", container=self.root)
        shown = self.call("identity.person.show", {"id": str(self.p.id)}, token=token, audience="platform",
                          container=self.root)
        self.assertEqual(shown["methods"], ["password", "recovery_code", "totp"])

    def test_a_session_checks_its_authenticator_code_again_to_unlock(self):
        token = self.sign_in()["token"]
        with self.assertRaises(Invalid):  # nothing enrolled yet
            self.call("identity.session.confirm", {"method": "totp", "proof": "123456"}, token=token)
        secret = self.call("identity.second_factor.enroll", {"method": "totp"}, token=token)["secret"]
        self.call("identity.second_factor.confirm",
                  {"method": "totp", "code": totp.code_at(secret, int(time.time() // 30) - 1)}, token=token)
        with self.assertRaises(Invalid):  # an emailed code is not one of these
            self.call("identity.session.confirm", {"method": "email_code", "proof": "123456"}, token=token)
        with self.assertRaises(Unauthenticated):
            self.call("identity.session.confirm", {"method": "totp", "proof": "000000"}, token=token)
        out = self.call("identity.session.confirm",
                        {"method": "totp", "proof": totp.code_at(secret, int(time.time() // 30))}, token=token)
        self.assertEqual(out, {"status": "confirmed", "method": "totp"})
        self.call("identity.me.show", token=token)  # the session goes on as it was
        for _ in range(3):
            with self.assertRaises(Unauthenticated):
                self.call("identity.session.confirm", {"method": "totp", "proof": "000000"}, token=token)
        with self.assertRaises(Limited):  # five tries a quarter of an hour
            self.call("identity.session.confirm", {"method": "totp", "proof": "000000"}, token=token)

    def test_a_container_can_ask_more_of_its_administrators(self):
        from siliconie.kernel.models import SettingValue
        from siliconie.kernel.settings import changed

        SettingValue.objects.create(container_id=self.org.id, key="identity.assurance.minimum",
                                    value={"manage": 2, "member": 1}, updated_at=timezone.now())
        changed("identity.assurance.minimum")
        token = self.sign_in()["token"]
        self.grants.grant(self.actor, "kernel.settings.read", self.org)
        self.call("identity.me.show", token=token)
        with self.assertRaises(Forbidden):
            self.call("kernel.settings.show", token=token, audience="manage")

    def test_a_one_factor_session_may_only_set_up_a_first_authenticator(self):
        from siliconie.kernel.models import SettingValue
        from siliconie.kernel.settings import changed

        SettingValue.objects.create(container_id=self.org.id, key="identity.assurance.minimum",
                                    value={"manage": 2, "member": 2}, updated_at=timezone.now())
        changed("identity.assurance.minimum")
        from siliconie.identity.models import Identifier

        Identifier.objects.update(kind="phone", value="+255712345678")  # no code to step up with
        ch = self.call("identity.sign_in.start", {"identifier": "+255712345678"})
        out = self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": PASSWORD})
        token = out["token"]
        self.assertEqual((out["assurance"], out["needs"]), (1, "second_factor_enrollment"))
        shown = self.call("identity.me.show", token=token)
        self.assertEqual((shown["assurance"], shown["needed"]), (1, 2))
        with self.assertRaises(Forbidden):
            self.call("identity.me.update", {"display_name": "X"}, token=token)
        secret = self.call("identity.second_factor.enroll", {"method": "totp"}, token=token)["secret"]
        done = self.call("identity.second_factor.confirm",
                         {"method": "totp", "code": totp.code_at(secret, int(time.time() // 30) - 1)}, token=token)
        self.assertEqual(len(done["recovery_codes"]), 10)
        # With an authenticator set up, a one-factor session can no longer change it, only step up.
        with self.assertRaises(Forbidden):
            self.call("identity.second_factor.enroll", {"method": "totp"}, token=token)
        with self.assertRaises(Forbidden):
            self.call("identity.recovery_codes.renew", {}, token=token)
        ch = self.call("identity.session.step_up", {"method": "totp"}, token=token)
        self.call("identity.sign_in.prove", {"challenge": ch["challenge"],
                                             "proof": totp.code_at(secret, int(time.time() // 30))})
        self.assertEqual(self.call("identity.me.show", token=token)["assurance"], 2)
        self.call("identity.me.update", {"display_name": "X"}, token=token)
