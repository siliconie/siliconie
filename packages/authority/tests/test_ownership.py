from siliconie.kernel import Conflict, Invalid, NotFound, Relation, ResourceRef
from siliconie.kernel.relations import relations

from siliconie.authority.application import access
from siliconie.authority.interface import api
from support import AuthorityTestCase

# A record type for these tests: owning one lets you change the container's description, collaborating lets you
# read its members. Real packages declare relations on their own records in their manifest.
RESOURCE = "container.note"
FOLDER = "container.folder"


class Records(AuthorityTestCase):
    """A place with an owner and two members, and record types with relations declared on them."""

    def setUp(self):
        super().setUp()
        relations.declare(Relation(RESOURCE, "owner", ["container.update", "container.member.read"]))
        relations.declare(Relation(RESOURCE, "collaborator", ["container.member.read"]))
        relations.declare(Relation(RESOURCE, "reader", ["container.member.read"], from_parent=["viewer", "owner"]))
        relations.declare(Relation(FOLDER, "owner", []))
        relations.declare(Relation(FOLDER, "viewer", [], from_parent=["viewer"]))
        self.addCleanup(lambda: [relations.forget(r, n) for r, n in (
            (RESOURCE, "owner"), (RESOURCE, "collaborator"), (RESOURCE, "reader"), (FOLDER, "owner"),
            (FOLDER, "viewer"))])
        self.boss, self.boss_token, self.org = self.owner()
        self.call("container.update", {"visibility": "public"}, token=self.boss_token, container=self.org["id"],
                  audience="manage")
        self.p, self.token = self.person("Asha")
        self.call("container.join", token=self.token, container=self.org["id"])
        self.q, self.q_token = self.person("Juma")
        self.call("container.join", token=self.q_token, container=self.org["id"])

    def decide(self, person, permission, record="n1"):
        return access.decide(self.ctx(person, self.org["id"]), permission, ResourceRef(RESOURCE, record))



class Ownership(Records):
    def test_owners_and_collaborators(self):
        api.claim(self.ctx(self.p, self.org["id"]), RESOURCE, "n1")
        self.assertTrue(self.decide(self.p, "container.update").allowed)
        self.assertEqual(self.decide(self.p, "container.update").by, "relationship")
        self.assertFalse(self.decide(self.q, "container.member.read").allowed)
        self.assertFalse(self.decide(self.p, "container.update", "n2").allowed)
        api.add_collaborator(self.ctx(self.p, self.org["id"]), RESOURCE, "n1", self.q.id)
        self.assertTrue(self.decide(self.q, "container.member.read").allowed)
        self.assertFalse(self.decide(self.q, "container.update").allowed)
        self.assertEqual(access.related_ids(self.ctx(self.q, self.org["id"]), "container.member.read"),
                         {RESOURCE: ["n1"]})
        with self.assertRaises(Conflict):
            api.claim(self.ctx(self.q, self.org["id"]), RESOURCE, "n1")

    def test_transfer_and_leaving(self):
        api.claim(self.ctx(self.p, self.org["id"]), RESOURCE, "n1")
        self.call("authority.ownership.transfer", {"resource": RESOURCE, "id": "n1", "to": str(self.q.id)},
                  token=self.boss_token, container=self.org["id"], audience="manage")
        self.assertEqual(api.owner_of(RESOURCE, "n1").owner, self.q.id)
        self.assertFalse(self.decide(self.p, "container.update").allowed)
        self.call("container.leave", token=self.q_token, container=self.org["id"])
        found = api.owner_of(RESOURCE, "n1")
        self.assertEqual((found.owner, found.status), (None, "container"))
        orphans = self.call("authority.ownership.list", {"status": "container"}, token=self.boss_token,
                            container=self.org["id"], audience="manage")
        self.assertEqual([r["id"] for r in orphans["items"]], ["n1"])
        stranger, _ = self.person("Stranger")
        with self.assertRaises(Conflict) as caught:
            self.call("authority.ownership.transfer", {"resource": RESOURCE, "id": "n1", "to": str(stranger.id)},
                      token=self.boss_token, container=self.org["id"], audience="manage")
        self.assertEqual(caught.exception.code, "not_member")

    def test_orphaning_policy_and_my_records(self):
        self.call("kernel.settings.set", {"key": "authority.ownership.on_leave", "value": "orphaned"},
                  token=self.boss_token, container=self.org["id"], audience="manage")
        api.claim(self.ctx(self.p, self.org["id"]), RESOURCE, "n1")
        mine = self.call("authority.ownership.mine", token=self.token, container=self.org["id"])
        self.assertEqual([r["id"] for r in mine["items"]], ["n1"])
        self.call("container.leave", token=self.token, container=self.org["id"])
        found = api.owner_of(RESOURCE, "n1")
        self.assertEqual(found.status, "orphaned")

    def test_a_record_in_another_tree_grants_nothing(self):
        other_boss, other_token, other = self.owner("Other")
        api.claim(self.ctx(other_boss, other["id"]), RESOURCE, "far")
        ctx = self.ctx(other_boss, self.org["id"])
        self.assertFalse(access.decide(ctx, "container.update", ResourceRef(RESOURCE, "far")).allowed)
        self.assertIsNone(api.owner_of(RESOURCE, "missing"))


class Relations(Records):
    """Any declared relation, given to a person, a role or a place's members, and coming down from above."""

    def as_boss(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def give(self, relation, kind, subject, record="n1", resource=RESOURCE):
        return self.as_boss("authority.relation.grant", {"resource": resource, "id": record, "relation": relation,
                                                          "kind": kind, "subject": str(subject)})

    def test_a_declared_relation_given_to_a_person_and_taken_back(self):
        api.claim(self.ctx(self.boss, self.org["id"]), RESOURCE, "n1")
        self.assertFalse(self.decide(self.q, "container.member.read").allowed)
        link = self.give("reader", "person", self.q.id)
        self.assertTrue(self.decide(self.q, "container.member.read").allowed)
        self.assertEqual(self.give("reader", "person", self.q.id)["id"], link["id"])  # once is enough
        listed = self.as_boss("authority.relation.list", {"resource": RESOURCE, "id": "n1"})
        self.assertEqual([(x["relation"], x["subject"]) for x in listed["links"]], [("reader", str(self.q.id))])
        self.as_boss("authority.relation.revoke", {"resource": RESOURCE, "id": "n1", "link": link["id"]})
        self.assertFalse(self.decide(self.q, "container.member.read").allowed)

    def test_what_cannot_be_given(self):
        api.claim(self.ctx(self.boss, self.org["id"]), RESOURCE, "n1")
        for relation, kind, subject, field, code in (
                ("owner", "person", self.q.id, "relation", "owner_by_transfer"),
                ("editor", "person", self.q.id, "relation", "relation_not_declared"),
                ("reader", "group", "x", "kind", "invalid"),
                ("reader", "person", "not-an-id", "subject", "invalid")):
            with self.assertRaises(Invalid) as caught:
                self.give(relation, kind, subject)
            self.assertEqual(caught.exception.fields, {field: code})
        stranger, _ = self.person("Stranger")
        with self.assertRaises(Conflict):
            self.give("reader", "person", stranger.id)

    def test_a_relation_given_to_a_role(self):
        self.as_boss("authority.role.create", {"code": "reviewer", "label": "Reviewer",
                                               "permissions": ["authority.assignment.read"]})
        api.claim(self.ctx(self.boss, self.org["id"]), RESOURCE, "n1")
        self.give("reader", "role", "reviewer")
        self.assertFalse(self.decide(self.q, "container.member.read").allowed)
        self.as_boss("authority.assignment.grant", {"person": str(self.q.id), "role": "reviewer"})
        self.assertTrue(self.decide(self.q, "container.member.read").allowed)
        self.assertFalse(self.decide(self.p, "container.member.read").allowed)
        self.assertEqual(access.related_ids(self.ctx(self.q, self.org["id"]), "container.member.read"),
                         {RESOURCE: ["n1"]})
        with self.assertRaises(NotFound):
            self.give("reader", "role", "no_such_role")

    def test_a_relation_given_to_a_places_members(self):
        api.claim(self.ctx(self.boss, self.org["id"]), RESOURCE, "n1")
        self.give("reader", "members", self.org["id"])
        self.assertTrue(self.decide(self.p, "container.member.read").allowed)
        self.assertTrue(self.decide(self.q, "container.member.read").allowed)
        self.call("container.leave", token=self.q_token, container=self.org["id"])
        self.assertFalse(self.decide(self.q, "container.member.read").allowed)
        _other_boss, _token, other = self.owner("Other")
        with self.assertRaises(Conflict) as caught:
            self.give("reader", "members", other["id"])
        self.assertEqual(caught.exception.code, "not_inside")

    def test_relations_come_down_from_the_record_above(self):
        ctx = self.ctx(self.boss, self.org["id"])
        for folder in ("top", "sub"):
            api.claim(ctx, FOLDER, folder)
        api.claim(ctx, RESOURCE, "n1")
        api.set_parent(ctx, FOLDER, "sub", FOLDER, "top")
        api.set_parent(ctx, RESOURCE, "n1", FOLDER, "sub")
        self.give("viewer", "person", self.q.id, record="top", resource=FOLDER)
        self.assertTrue(self.decide(self.q, "container.member.read").allowed)  # top -> sub -> n1
        self.assertEqual(api.relations_on(self.ctx(self.q, self.org["id"]), RESOURCE, "n1"), {"reader"})
        self.assertEqual(access.related_ids(self.ctx(self.q, self.org["id"]), "container.member.read"),
                         {RESOURCE: ["n1"]})
        self.assertFalse(self.decide(self.p, "container.member.read").allowed)
        with self.assertRaises(Invalid) as caught:
            api.set_parent(ctx, FOLDER, "top", FOLDER, "sub")
        self.assertEqual(caught.exception.fields, {"parent": "parent_cycle"})
        api.set_parent(ctx, RESOURCE, "n1")  # taken out
        self.assertFalse(self.decide(self.q, "container.member.read").allowed)
        api.set_parent(ctx, RESOURCE, "n1", FOLDER, "sub")
        api.release(ctx, FOLDER, "sub")  # the folder is gone: n1 no longer sits under it
        self.assertFalse(self.decide(self.q, "container.member.read").allowed)

    def test_leaving_takes_back_what_was_given_by_name(self):
        api.claim(self.ctx(self.boss, self.org["id"]), RESOURCE, "n1")
        self.give("reader", "person", self.q.id)
        self.call("container.leave", token=self.q_token, container=self.org["id"])
        listed = self.as_boss("authority.relation.list", {"resource": RESOURCE, "id": "n1"})
        self.assertEqual(listed["links"], [])
