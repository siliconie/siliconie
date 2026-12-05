from siliconie.kernel import Conflict, Relation, ResourceRef
from siliconie.kernel.relations import relations

from siliconie.authority.application import access
from siliconie.authority.interface import api
from support import AuthorityTestCase

# A record type for these tests: owning one lets you change the container's description, collaborating lets you
# read its members. Real packages declare relations on their own records in their manifest.
RESOURCE = "container.note"


class Ownership(AuthorityTestCase):
    def setUp(self):
        super().setUp()
        relations.declare(Relation(RESOURCE, "owner", ["container.update", "container.member.read"]))
        relations.declare(Relation(RESOURCE, "collaborator", ["container.member.read"]))
        self.addCleanup(lambda: [relations._grants.pop((RESOURCE, n), None) for n in ("owner", "collaborator")])
        self.boss, self.boss_token, self.org = self.owner()
        self.call("container.update", {"visibility": "public"}, token=self.boss_token, container=self.org["id"],
                  audience="manage")
        self.p, self.token = self.person("Asha")
        self.call("container.join", token=self.token, container=self.org["id"])
        self.q, self.q_token = self.person("Juma")
        self.call("container.join", token=self.q_token, container=self.org["id"])

    def decide(self, person, permission, record="n1"):
        return access.decide(self.ctx(person, self.org["id"]), permission, ResourceRef(RESOURCE, record))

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
