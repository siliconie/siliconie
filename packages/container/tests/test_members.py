from datetime import timedelta

from django.core import mail
from django.utils import timezone

from siliconie.kernel import Conflict, NotFound, deliver, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import AuditRecord, OutboxEvent

from siliconie.container.application.ports import MemberGuard
from siliconie.container.interface import api
from siliconie.container.models import Invitation, Membership
from siliconie.identity.application.events import AccountClosed, PersonRegistered
from support import MANAGE, MEMBER, ContainerTestCase


class Joining(ContainerTestCase):
    def setUp(self):
        super().setUp()
        self.admin, self.admin_token, self.org = self.owner()
        self.p, self.token = self.person()
        self.grant(self.p, MEMBER, self.root)
        self.grant(self.p, MEMBER, self.org["id"])
        self.visibility("protected")

    def manage(self, op, data=None):
        return self.call(op, data, token=self.admin_token, container=self.org["id"], audience="manage")

    def visibility(self, value):
        self.manage("container.update", {"visibility": value})

    def test_public_containers_take_members_directly(self):
        self.visibility("public")
        joined = self.call("container.join", token=self.token, container=self.org["id"])
        self.assertEqual(joined["status"], "active")
        self.assertTrue(api.is_member(self.p.id, self.org["id"]))
        self.call("container.leave", token=self.token, container=self.org["id"])
        self.assertFalse(api.is_member(self.p.id, self.org["id"]))
        self.call("container.join", token=self.token, container=self.org["id"])  # leaving is not a ban

    def test_a_removed_member_needs_an_invitation(self):
        self.visibility("public")
        self.call("container.join", token=self.token, container=self.org["id"])
        self.manage("container.member.remove", {"member": str(self.p.id)})
        with self.assertRaises(Conflict) as caught:
            self.call("container.join", token=self.token, container=self.org["id"])
        self.assertEqual(caught.exception.code, "member_removed")
        inv = self.manage("container.invitation.create", {"type": "actor", "invitee": str(self.p.id)})
        self.call("container.invitation.accept", {"code": inv["code"]}, token=self.token, container=self.org["id"])
        self.assertTrue(api.is_member(self.p.id, self.org["id"]))

    def test_protected_containers_take_requests(self):
        with self.assertRaises(Conflict) as caught:
            self.call("container.join", token=self.token, container=self.org["id"])
        self.assertEqual(caught.exception.code, "join_closed")
        req = self.call("container.join_request.make", {"note": "Hi"}, token=self.token, container=self.org["id"])
        with self.assertRaises(Conflict):
            self.call("container.join_request.make", token=self.token, container=self.org["id"])
        waiting = self.manage("container.join_request.list")
        self.assertEqual([(r["id"], r["name"]) for r in waiting["items"]], [(req["id"], "Asha")])
        self.manage("container.join_request.approve", {"id": req["id"]})
        self.assertTrue(api.is_member(self.p.id, self.org["id"]))
        joined = OutboxEvent.objects.filter(name="container.member.joined").last()
        self.assertEqual((joined.payload["origin"], joined.payload["roles"]), ("request", ["member"]))

    def test_private_containers_cannot_be_found_or_asked(self):
        self.visibility("private")
        found = self.call("container.search", {"text": "acme"}, token=self.token)
        self.assertEqual(found["items"], [])
        with self.assertRaises(NotFound):
            self.call("container.by_address", {"address": "acme"}, token=self.token)
        with self.assertRaises(Conflict) as caught:
            self.call("container.join_request.make", token=self.token, container=self.org["id"])
        self.assertEqual(caught.exception.code, "requests_closed")
        # The owner, a member, still finds it.
        self.assertEqual(self.call("container.by_address", {"address": "acme"}, token=self.admin_token)["id"],
                         self.org["id"])

    def test_administrators_add_suspend_and_cannot_cut_off_themselves(self):
        self.manage("container.member.add", {"person": str(self.p.id), "roles": ["manager"]})
        listed = self.manage("container.member.list")
        self.assertEqual(sorted(m["name"] for m in listed["items"]), ["Asha", "Owner"])
        self.manage("container.member.suspend", {"member": str(self.p.id)})
        with self.assertRaises(Conflict) as caught:
            self.manage("container.member.add", {"person": str(self.p.id)})
        self.assertEqual(caught.exception.code, "member_suspended")
        with self.assertRaises(Conflict) as caught:
            self.manage("container.member.remove", {"member": str(self.admin.id)})
        self.assertEqual(caught.exception.code, "own_place")


class Invitations(ContainerTestCase):
    def setUp(self):
        super().setUp()
        self.admin, self.admin_token, self.org = self.owner()

    def manage(self, op, data=None):
        return self.call(op, data, token=self.admin_token, container=self.org["id"], audience="manage")

    def guest(self, email):
        p, token = self.person(email, "Guest")
        self.grant(p, MEMBER, self.org["id"])
        return p, token

    def test_a_link_works_until_used_up_and_keeps_no_code(self):
        inv = self.manage("container.invitation.create", {"type": "link", "max_uses": 2, "roles": ["viewer"]})
        self.assertTrue(inv["code"].startswith("inv_"))
        self.assertNotIn(inv["code"], str(list(Invitation.objects.values())))
        recorded = str(list(AuditRecord.objects.values())) + str(list(OutboxEvent.objects.values()))
        self.assertNotIn(inv["code"], recorded)
        for email in ("a@example.com", "b@example.com"):
            _p, token = self.guest(email)
            # holding only the code, a person learns which place it opens, from the platform's root
            self.grant(_p, MEMBER, self.root)
            found = self.call("container.invitation.find", {"code": inv["code"]}, token=token)
            self.assertEqual((found["container"]["id"], found["roles"]), (self.org["id"], ["viewer"]))
            shown = self.call("container.invitation.show", {"code": inv["code"]}, token=token,
                              container=self.org["id"])
            self.assertEqual((shown["container"]["name"], shown["email"]), ("Acme", ""))
            self.call("container.invitation.accept", {"code": inv["code"]}, token=token, container=self.org["id"])
        _p, token = self.guest("c@example.com")
        with self.assertRaises(Conflict) as caught:
            self.call("container.invitation.accept", {"code": inv["code"]}, token=token, container=self.org["id"])
        self.assertEqual(caught.exception.code, "invitation_accepted")
        self.grant(_p, MEMBER, self.root)
        with self.assertRaises(NotFound):
            self.call("container.invitation.find", {"code": inv["code"]}, token=token)
        joined = OutboxEvent.objects.filter(name="container.member.joined").last()
        self.assertEqual(joined.payload["roles"], ["viewer"])

    def test_an_email_invitation_needs_that_verified_address(self):
        made = self.manage("container.invitation.create", {"type": "email", "email": "Neema@Example.com"})
        code = made["code"]  # the one inviting gets it too, to share: it opens only for that address
        self.assertIn(code, mail.outbox[-1].body)
        self.assertEqual(mail.outbox[-1].to, ["neema@example.com"])
        _p, other = self.guest("someone@example.com")
        with self.assertRaises(Conflict) as caught:
            self.call("container.invitation.accept", {"code": code}, token=other, container=self.org["id"])
        self.assertEqual(caught.exception.code, "invitation_for_someone_else")
        _p, neema = self.guest("neema@example.com")
        self.call("container.invitation.accept", {"code": code}, token=neema, container=self.org["id"])

    def test_an_invitation_email_has_a_join_button_where_the_platform_set_a_link(self):
        from siliconie.kernel.models import SettingValue
        from siliconie.kernel.settings import changed

        SettingValue.objects.update_or_create(container_id=self.org["id"], key="container.invitation.link",
                                              defaults={"value": "https://example.com/join/{code}",
                                                        "updated_at": timezone.now()})
        changed("container.invitation.link")
        made = self.manage("container.invitation.create", {"type": "email", "email": "juma@example.com",
                                                           "roles": ["viewer"]})
        self.assertEqual(made["link"], f"https://example.com/join/{made['code']}")
        sent = mail.outbox[-1]
        self.assertIn(made["link"], sent.body)
        self.assertIn("as Viewer", sent.body)
        html, kind = sent.alternatives[0]
        self.assertEqual(kind, "text/html")
        self.assertIn(f'href="{made["link"]}"', html)
        self.assertIn("Join Acme", html)

    def test_a_place_on_its_own_root_takes_the_platforms_link_and_look(self):
        from siliconie.container.application.ports import store
        from siliconie.kernel.models import SettingValue
        from siliconie.kernel.settings import changed

        platform = store().containers.roots()[0].id
        self.assertNotEqual(platform, self.org["id"])  # Acme stands on its own, like a SonicPesa business
        for key, value in (("container.invitation.link", "https://example.com/join/{code}"),
                           ("kernel.email.brand", "Example Pay"), ("kernel.email.color", "#22C08A")):
            SettingValue.objects.update_or_create(container_id=platform, key=key,
                                                  defaults={"value": value, "updated_at": timezone.now()})
            changed(key)
        made = self.manage("container.invitation.create", {"type": "email", "email": "neema@example.com"})
        self.assertEqual(made["link"], f"https://example.com/join/{made['code']}")
        sent = mail.outbox[-1]
        self.assertIn(made["link"], sent.body)
        html, _kind = sent.alternatives[0]
        self.assertIn(f'href="{made["link"]}"', html)
        self.assertIn("Example Pay", html)
        self.assertIn("#22C08A", html)

    def test_cancelled_expired_and_foreign_codes_are_refused(self):
        inv = self.manage("container.invitation.create", {"type": "link"})
        self.manage("container.invitation.cancel", {"id": inv["id"]})
        _p, token = self.guest("a@example.com")
        with self.assertRaises(Conflict):
            self.call("container.invitation.accept", {"code": inv["code"]}, token=token, container=self.org["id"])
        late = self.manage("container.invitation.create", {"type": "link"})
        Invitation.objects.filter(id=late["id"]).update(expires_at=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(Conflict) as caught:
            self.call("container.invitation.accept", {"code": late["code"]}, token=token, container=self.org["id"])
        self.assertEqual(caught.exception.code, "invitation_expired")
        other = self.call("container.child.create", {"kind": "team", "name": "Sales"}, token=self.admin_token,
                          container=self.org["id"], audience="manage")
        self.grant(self.admin, MANAGE, other["id"])
        elsewhere = self.call("container.invitation.create", {"type": "link"}, token=self.admin_token,
                              container=other["id"], audience="manage")
        with self.assertRaises(NotFound):
            self.call("container.invitation.show", {"code": elsewhere["code"]}, token=token,
                      container=self.org["id"])

    def test_a_person_invited_by_handle_answers_from_their_own_list(self):
        p, token = self.guest("neema@example.com")
        self.grant(p, MEMBER, self.root)
        from siliconie.identity.application.profiles import set_handle

        set_handle("person", p.id, "neema")
        with self.assertRaises(Exception):
            self.manage("container.invitation.create", {"type": "actor", "handle": "nobody"})
        inv = self.manage("container.invitation.create", {"type": "actor", "handle": "@Neema", "roles": ["viewer"]})
        listed = self.manage("container.invitation.list", {"status": "pending"})["items"]
        self.assertEqual([(i["invitee_name"], i["invitee_handle"]) for i in listed], [("Guest", "neema")])
        mine = self.call("container.invitation.mine", token=token)
        self.assertEqual([(i["id"], i["container"]["id"], i["roles"]) for i in mine],
                         [(inv["id"], self.org["id"], ["viewer"])])
        other, other_token = self.guest("other@example.com")
        self.grant(other, MEMBER, self.root)
        self.assertEqual(self.call("container.invitation.mine", token=other_token), [])
        with self.assertRaises(NotFound):
            self.call("container.invitation.respond", {"id": inv["id"], "accept": True}, token=other_token)
        self.call("container.invitation.respond", {"id": inv["id"], "accept": True}, token=token)
        self.assertTrue(api.is_member(p.id, self.org["id"]))
        self.assertEqual(self.call("container.invitation.mine", token=token), [])
        # an email invitation shows to whoever holds that verified address, and can be turned down
        self.manage("container.invitation.create", {"type": "email", "email": "other@example.com"})
        (offer,) = self.call("container.invitation.mine", token=other_token)
        self.call("container.invitation.respond", {"id": offer["id"], "accept": False}, token=other_token)
        self.assertFalse(api.is_member(other.id, self.org["id"]))
        self.assertEqual(self.call("container.invitation.mine", token=other_token), [])

    def test_invitations_can_be_turned_off(self):
        from test_tree import setting

        setting(self.org["id"], "container.invitations.open", False)
        with self.assertRaises(Conflict) as caught:
            self.manage("container.invitation.create", {"type": "link"})
        self.assertEqual(caught.exception.code, "invitations_closed")


class Listeners(ContainerTestCase):
    def test_signing_up_in_the_root_joins_it_and_closing_ends_it(self):
        p, _token = self.person()
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                ctx.emit(PersonRegistered(person=p.id))
        deliver()
        self.assertTrue(api.is_member(p.id, self.root.id))
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                ctx.emit(AccountClosed(person=p.id))
        deliver()
        self.assertEqual(Membership.objects.get(member_id=p.id).status, "left")

    def test_personal_data(self):
        from siliconie.container.application.personal import erase_person, export_person

        _admin, _t, org = self.owner()
        exported = export_person(None, _admin.id)
        self.assertEqual(str(exported["memberships"][0]["container"]), org["id"])
        self.assertEqual(erase_person(None, _admin.id), 1)
        self.assertFalse(api.is_member(_admin.id, org["id"]))


class Api(ContainerTestCase):
    def test_membership_through_ancestors(self):
        admin, token, org = self.owner()
        team = self.call("container.child.create", {"kind": "team", "name": "Sales"}, token=token,
                         container=org["id"], audience="manage")
        p, _token = self.person()
        self.call("container.member.add", {"person": str(p.id)}, token=token, container=org["id"],
                  audience="manage")
        self.assertFalse(api.is_member(p.id, team["id"]))
        self.assertTrue(api.is_member(p.id, team["id"], through_ancestors=True))
        self.assertEqual([str(c.id) for c in api.ancestors(team["id"])], [org["id"]])
        self.assertEqual([str(c.id) for c in api.descendants(org["id"])], [team["id"]])
        self.assertEqual(set(api.member_ids(org["id"])), {admin.id, p.id})
        self.assertEqual(api.root().id, self.root.id)
        self.assertTrue(api.ensure_kind("ward", "Ward", package="hospital"))
        self.assertFalse(api.ensure_kind("ward", "Ward", package="hospital"))


@plugin("keep_everyone")
class KeepEveryone(MemberGuard):
    def check(self, ctx, container_id, member_id, action):
        raise Conflict(code="keep_" + action)


class Guard(Joining):
    def test_a_guard_can_keep_a_member(self):
        self.manage("container.member.add", {"person": str(self.p.id)})
        with registry.use("container.member_guard", KeepEveryone()):
            for op, code in (("container.member.suspend", "keep_suspend"), ("container.member.remove", "keep_remove")):
                with self.assertRaises(Conflict) as caught:
                    self.manage(op, {"member": str(self.p.id)})
                self.assertEqual(caught.exception.code, code)
            with self.assertRaises(Conflict) as caught:
                self.call("container.leave", token=self.token, container=self.org["id"])
            self.assertEqual(caught.exception.code, "keep_leave")
        self.assertTrue(api.is_member(self.p.id, self.org["id"]))

