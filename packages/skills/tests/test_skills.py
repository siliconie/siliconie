from django.test import SimpleTestCase

from siliconie.kernel import Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.skills.application import personal
from siliconie.skills.domain import entities as e
from siliconie.skills.domain import rules
from siliconie.skills.domain.errors import Rejected
from siliconie.skills.interface import api as skills

from support import SkillsTestCase


class Layers(LayerTests):
    package = "siliconie.skills"


class Attacks(AttackTests):
    packages = ["skills"]


class Rules(SimpleTestCase):
    def test_levels_and_fit(self):
        self.assertEqual((rules.level(3), rules.level("expert")), (3, 4))
        for wrong in (0, 5, "guru", True):
            with self.assertRaises(Rejected):
                rules.level(wrong)
        a, b = "a", "b"
        needs = [e.Need(None, None, "position", "1", a, 3, True), e.Need(None, None, "position", "1", b, 2, False)]
        out = rules.fit(needs, {a: 3})
        self.assertEqual(([r["state"] for r in out["rows"]], out["ready"], out["score"]), (["met", "missing"], True,
                                                                                          67))
        self.assertFalse(rules.fit(needs, {a: 1})["ready"])


class Base(SkillsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.excel = self.act("skill.create", {"name": "Excel", "category": "Software"})
        self.swahili = self.act("skill.create", {"name": "Kiswahili", "category": "languages"})
        job = self.call("positions.job.create", {"title": "Accountant"}, self.boss, self.shop)
        self.seat = self.call("positions.position.create", {"job": job["id"]}, self.boss, self.shop)
        self.asha, self.juma = self.person("Asha"), self.person("Juma")
        self.join(self.asha, self.shop)
        self.join(self.juma, self.shop)

    def act(self, operation, data, by=None):
        return self.call(f"skills.{operation}", data, by or self.boss, self.shop)

    def mine(self, operation, data, who):
        return self.call(f"skills.mine.{operation}", data, who, self.shop, audience="member")


class Catalogue(Base):
    def test_the_catalogue(self):
        self.assertEqual(self.excel["category"], "software")
        with self.assertRaises(Invalid):
            self.act("skill.create", {"name": "excel"})
        self.act("skill.update", {"id": self.swahili["id"], "archived": True})
        self.assertEqual([s["name"] for s in self.act("skill.list", {})["items"]], ["Excel"])
        with self.assertRaises(Invalid):
            self.act("person.set", {"person": str(self.asha.id), "skill": self.swahili["id"], "level": 2})


class Holding(Base):
    def test_members_say_staff_confirm(self):
        held = self.mine("set", {"skill": self.excel["id"], "level": 2, "evidence": "Daily reports"}, self.asha)
        self.assertEqual((held["level_name"], held["verified"]), ("intermediate", False))
        confirmed = self.act("person.set", {"person": str(self.asha.id), "skill": self.excel["id"], "level": 3})
        self.assertEqual((confirmed["id"], confirmed["verified"], confirmed["verified_by_name"]),
                         (held["id"], True, "Boss"))
        again = self.mine("set", {"skill": self.excel["id"], "level": 4}, self.asha)
        self.assertFalse(again["verified"])  # a new level waits to be confirmed again
        self.mine("set", {"skill": self.excel["id"], "level": 1}, self.juma)
        found = self.act("skill.holders", {"skill": self.excel["id"], "at_least": 2})["items"]
        self.assertEqual([h["name"] for h in found], ["Asha"])
        with self.assertRaises(NotFound):
            self.mine("remove", {"id": again["id"]}, self.juma)
        self.mine("remove", {"id": again["id"]}, self.asha)
        self.assertEqual(self.mine("list", {}, self.asha)["items"], [])

    def test_only_members_hold_skills_and_staff_see_them(self):
        stranger = self.person("Stranger")
        with self.assertRaises(Invalid):
            self.act("person.set", {"person": str(stranger.id), "skill": self.excel["id"], "level": 2})
        with self.assertRaises(Forbidden):
            self.call("skills.person.show", {"person": str(self.asha.id)}, self.juma, self.shop)
        other, other_shop = self.owner("Other")
        with self.assertRaises(Invalid):
            self.call("skills.skill.holders", {"skill": self.excel["id"]}, other, other_shop)


class Needs(Base):
    def test_a_position_s_needs_and_who_fits(self):
        target = {"target_type": "position", "target_id": self.seat["id"]}
        self.act("need.set", {**target, "skill": self.excel["id"], "level": 3})
        self.act("need.set", {**target, "skill": self.swahili["id"], "level": 2, "required": False})
        listed = self.act("need.list", target)
        self.assertEqual((listed["title"], [n["skill_name"] for n in listed["items"]]), ("Accountant",
                                                                                         ["Excel", "Kiswahili"]))
        self.act("person.set", {"person": str(self.asha.id), "skill": self.excel["id"], "level": 3})
        self.act("person.set", {"person": str(self.juma.id), "skill": self.excel["id"], "level": 2})
        self.act("person.set", {"person": str(self.juma.id), "skill": self.swahili["id"], "level": 4})
        fit = self.act("fit.show", {**target, "person": str(self.juma.id)})
        self.assertEqual(([n["state"] for n in fit["needs"]], fit["ready"]), (["short", "met"], False))
        ranked = self.act("fit.rank", target)["items"]
        self.assertEqual([r["name"] for r in ranked], ["Asha", "Juma"])  # ready first
        mine = self.mine("fit", target, self.asha)
        self.assertTrue(mine["ready"])
        self.assertEqual(skills.needs("position", self.seat["id"])[0]["name"], "Excel")
        other, other_shop = self.owner("Other")
        with self.assertRaises(Invalid):
            self.call("skills.need.list", target, other, other_shop)
        with self.assertRaises(Invalid):
            self.act("need.list", {"target_type": "planet", "target_id": "1"})

    def test_training_says_a_skill_is_held(self):
        with system_context(self.id_of(self.shop)) as ctx:
            skills.hold(ctx, self.asha.id, self.excel["id"], 2, "Passed Excel II")
            skills.hold(ctx, self.asha.id, self.excel["id"], 1)  # a lower level does not lower it
        found = self.act("person.show", {"person": str(self.asha.id)})["items"]
        self.assertEqual((found[0]["level"], found[0]["verified"], found[0]["evidence"]), (2, True, "Passed Excel II"))

    def test_a_person_s_data(self):
        self.mine("set", {"skill": self.excel["id"], "level": 2}, self.asha)
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.asha.id)["skills"][0]["skill"], "Excel")
            self.assertEqual(personal.erase(ctx, self.asha.id), 1)
