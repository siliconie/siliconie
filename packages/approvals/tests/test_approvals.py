from contextlib import ExitStack
from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.test import SimpleTestCase
from support import ApprovalsTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, TypeSpec, registry, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.approvals.domain import entities as e
from siliconie.approvals.domain import rules
from siliconie.approvals.interface import api as approvals
from siliconie.approvals.interface.api import About, Subject, fingerprint
from siliconie.notifications.models import Notification

ORDER = "test.order"


class Orders(Subject):
    """Purchase orders that live in memory."""

    type = ORDER
    label = "Orders"

    def __init__(self):
        self.orders, self.told, self.fails = {}, [], False

    def describe(self, ctx, subject_id):
        found = self.orders.get(subject_id)
        if found is None or found["place"] != ctx.container.id:
            return None
        return About(title=f"Order {subject_id}", amount=found["total"], currency=found.get("currency", "TZS"),
                     fingerprint=fingerprint(found["total"]), involved=tuple(found.get("involved", ())))

    def approved(self, ctx, subject_id, request):
        if self.fails:
            raise Conflict("The supplier closed.")
        self.told.append((subject_id, request.status))

    def rejected(self, ctx, subject_id, request):
        self.told.append((subject_id, request.status))


class Layers(LayerTests):
    package = "siliconie.approvals"


class Attacks(AttackTests):
    packages = ["approvals"]


class Rules(SimpleTestCase):
    def flow(self, place, fixed=False, steps=()):
        return e.Flow(id=place, container_id=place, subject_type=ORDER, fixed=fixed, steps=list(steps), currency="TZS")

    def test_the_nearest_flow_counts_unless_one_above_is_fixed(self):
        a, b, c = (UUID(int=n) for n in (1, 2, 3))
        self.assertIsNone(rules.reaching({}, [a, b, c]))
        flows = {a: self.flow(a), b: self.flow(b)}
        self.assertEqual(rules.reaching(flows, [a, b, c]).container_id, b)
        flows[a] = self.flow(a, fixed=True)
        self.assertEqual(rules.reaching(flows, [a, b, c]).container_id, a)

    def test_an_amount_that_cannot_be_compared_needs_every_step(self):
        flow = self.flow(UUID(int=1), steps=[e.Step("Manager", ["manager"]),
                                             e.Step("Owner", ["owner"], above=Decimal("1000"))])

        def titles(total, currency="TZS"):
            return [s.title for s in rules.needed_steps(flow, total, currency)]

        self.assertEqual(titles(Decimal("1000")), ["Manager"])
        self.assertEqual(titles(Decimal("1000.01")), ["Manager", "Owner"])
        self.assertEqual(titles(Decimal("5"), "USD"), ["Manager", "Owner"])
        self.assertEqual(titles(None), ["Manager", "Owner"])


class Approvals(ApprovalsTestCase):
    def setUp(self):
        super().setUp()
        self.orders = Orders()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec(ORDER), implements={ORDER: ["approvals.subject"]}))
        stack.enter_context(registry.use("approvals.subject", self.orders))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.place = self.owner("Boss")
        self.ann, self.ann_token = self.staff("Ann", "manager")
        self.ben, self.ben_token = self.staff("Ben", "manager")

    def staff(self, name, role, place=None):
        p, token = self.person(name)
        place = place or self.place
        self.join(p, place)
        self.grant_command(p, role, place["id"])
        return p, token

    def order(self, key="1", total="500", place=None, **extra):
        self.orders.orders[key] = {"place": UUID((place or self.place)["id"]), "total": Decimal(total), **extra}

    def ask(self, person, key="1", place=None, note=""):
        """Ask as another package would, inside its own operation."""
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            out = approvals.ask(self.ctx(person, (place or self.place)["id"]), ORDER, key, note)
        self.settle()
        return out

    def manage(self, token, operation, data=None, place=None):
        return self.call(operation, data, token=token, container=(place or self.place)["id"], audience="manage")

    def decide(self, token, request, answer="approve", note="", **extra):
        return self.manage(token, "approvals.request.decide",
                           {"id": str(request["id"]), "answer": answer, "note": note}, **extra)

    def flow(self, steps, place=None, token=None, **extra):
        return self.manage(token or self.boss_token, "approvals.flow.set",
                           {"subject_type": ORDER, "steps": steps, **extra}, place=place)

    def refused(self, code, call, *args, error=Conflict, **kwargs):
        with self.assertRaises(error) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, steps, **extra):
        with self.assertRaises(Invalid) as caught:
            self.flow(steps, **extra)
        self.assertEqual(caught.exception.fields, fields)

    def notices(self, person):
        return list(Notification.objects.filter(recipient_id=person.id, type__startswith="approvals.")
                    .order_by("id").values_list("type", flat=True))

    # -- deciding ---------------------------------------------------------------------------------------------------
    def test_with_no_flow_one_owner_or_manager_agrees_but_never_the_asker(self):
        self.order()
        asked = self.ask(self.ann, note="For the site")
        self.assertEqual((asked["status"], asked["amount"], asked["step"]), ("waiting", "500.00", 1))
        self.refused("approval_own_work", self.decide, self.ann_token, asked)
        self.assertEqual(self.manage(self.ann_token, "approvals.request.waiting")["items"], [])
        self.assertEqual([r["id"] for r in self.manage(self.ben_token, "approvals.request.waiting")["items"]],
                         [str(asked["id"])])
        self.assertEqual(self.notices(self.ann), [])
        self.assertEqual((self.notices(self.ben), self.notices(self.boss)), (["approvals.waiting"],) * 2)
        done = self.decide(self.ben_token, asked, note="Fine")
        self.assertEqual((done["status"], done["can"], done["steps"][0]["decisions"][0]["person"]["name"]),
                         ("approved", [], "Ben"))
        self.assertEqual(self.orders.told, [("1", "approved")])
        self.assertEqual(self.notices(self.ann), ["approvals.approved"])
        self.refused("approval_finished", self.decide, self.boss_token, asked)

    def test_whoever_worked_on_it_cannot_decide_either(self):
        self.order(involved=[self.ben.id])
        asked = self.ask(self.ann)
        self.refused("approval_own_work", self.decide, self.ben_token, asked)
        self.orders.orders["1"]["involved"] = [self.boss.id]  # found out later
        self.refused("approval_own_work", self.decide, self.boss_token, asked)

    def test_steps_go_in_order_and_a_person_counts_once(self):
        self.flow([{"title": "Check", "roles": ["manager", "owner"]},
                   {"title": "Agree", "roles": ["manager", "owner"], "needed": 2}])
        cat, cat_token = self.staff("Cat", "manager")
        self.order()
        asked = self.ask(self.ann)
        first = self.decide(self.ben_token, asked)
        self.assertEqual((first["status"], first["step"], first["step_title"]), ("waiting", 2, "Agree"))
        self.refused("approval_decided_once", self.decide, self.ben_token, asked)
        self.assertEqual(self.decide(cat_token, asked)["status"], "waiting")
        self.assertEqual(self.orders.told, [])
        self.assertEqual(self.decide(self.boss_token, asked)["status"], "approved")

    def test_only_the_people_of_the_step_decide(self):
        self.flow([{"title": "Ben", "people": [str(self.ben.id)]}, {"title": "Boss", "roles": ["owner"]}])
        self.order()
        asked = self.ask(self.ann)
        self.refused("approval_not_yours", self.decide, self.boss_token, asked)
        self.decide(self.ben_token, asked)
        self.assertEqual(self.decide(self.boss_token, asked)["status"], "approved")

    def test_one_refusal_ends_it_and_says_why(self):
        self.order()
        asked = self.ask(self.ann)
        with self.assertRaises(Invalid) as caught:
            self.decide(self.ben_token, asked, "reject", " ")
        self.assertEqual(caught.exception.fields, {"note": "required"})
        self.assertEqual(self.decide(self.ben_token, asked, "reject", "Too much")["status"], "rejected")
        self.assertEqual(self.orders.told, [("1", "rejected")])
        self.assertEqual(Notification.objects.get(recipient_id=self.ann.id, type="approvals.rejected").body, "Too much")
        self.assertEqual(self.ask(self.ann)["status"], "waiting")  # ask again

    def test_approving_what_changed_since_is_refused(self):
        self.order()
        asked = self.ask(self.ann)
        self.orders.orders["1"]["total"] = Decimal("900000")
        self.refused("approval_subject_changed", self.decide, self.ben_token, asked)
        self.assertEqual(self.manage(self.ann_token, "approvals.request.withdraw", {"id": str(asked["id"])})["status"],
                         "withdrawn")
        again = self.ask(self.ann)
        self.assertEqual(again["amount"], "900000.00")
        self.decide(self.ben_token, again)
        here = self.ctx(self.ann, self.place["id"])
        self.assertTrue(approvals.stands(here, ORDER, "1"))
        self.refused("approval_given", self.ask, self.ann)
        self.orders.orders["1"]["total"] = Decimal("1")
        self.assertFalse(approvals.stands(here, ORDER, "1"))

    def test_when_the_work_fails_nothing_was_decided(self):
        self.order()
        asked = self.ask(self.ann)
        self.orders.fails = True
        with self.assertRaises(Conflict):
            self.decide(self.ben_token, asked)
        shown = self.manage(self.ben_token, "approvals.request.show", {"id": str(asked["id"])})
        self.assertEqual((shown["status"], shown["steps"][0]["decisions"], shown["can"]),
                         ("waiting", [], ["approve", "reject"]))
        self.orders.fails = False
        self.assertEqual(self.decide(self.ben_token, asked)["status"], "approved")

    def test_only_one_request_waits_and_the_owning_package_can_drop_it(self):
        self.order()
        asked = self.ask(self.ann)
        self.refused("approval_waiting", self.ask, self.ben)
        self.refused("approval_not_asked_by_you", self.manage, self.ben_token, "approvals.request.withdraw",
                     {"id": str(asked["id"])})
        here = self.ctx(self.ann, self.place["id"])
        with transaction.atomic():
            self.assertTrue(approvals.drop(here, ORDER, "1"))
            self.assertFalse(approvals.drop(here, ORDER, "1"))
        self.assertEqual(approvals.latest(here, ORDER, "1")["status"], "withdrawn")

    def test_a_service_cannot_decide(self):
        self.order()
        asked = self.ask(self.ann)
        with system_context(UUID(self.place["id"])) as ctx:
            from siliconie.approvals.application import requests
            from siliconie.approvals.domain.errors import Refused

            with self.assertRaises(Refused) as caught:
                requests.decide(ctx, asked["id"], "approve")
        self.assertEqual(caught.exception.code, "approval_needs_person")

    # -- flows ------------------------------------------------------------------------------------------------------
    def test_a_flow_by_amount_and_one_with_no_steps(self):
        self.flow([{"title": "Manager", "roles": ["manager"]}, {"title": "Owner", "roles": ["owner"], "above": "1000"}],
                  currency="tzs")
        self.order("small", "1000")
        self.order("big", "1001")
        self.assertEqual([self.ask(self.ann, k)["steps_total"] for k in ("small", "big")], [1, 2])
        self.flow([])
        self.order("free")
        self.assertEqual(self.ask(self.ann, "free")["status"], "approved")
        self.assertEqual(self.orders.told, [("free", "approved")])
        big = approvals.latest(self.ctx(self.ann, self.place["id"]), ORDER, "big")
        self.assertEqual((big["status"], big["steps_total"]), ("waiting", 2))  # asked before the change

    def test_wrong_steps_are_named(self):
        who = str(self.ben.id)
        stranger, _ = self.person("Stranger")
        for steps, fields in [
            ([{"title": "A"}], {"steps.1": "approval_step_names_nobody"}),
            ([{"roles": ["owner"]}], {"steps.1.title": "required"}),
            ([{"title": "A", "roles": ["owner"]}, {"title": "B", "people": ["x"]}],
             {"steps.2.people": "invalid_approval_person"}),
            ([{"title": "A", "people": [who, who], "needed": 2}], {"steps.1.needed": "approval_needs_more_people"}),
            ([{"title": "A", "roles": ["owner"], "needed": 0}], {"steps.1.needed": "out_of_range"}),
            ([{"title": "A", "roles": ["owner"], "above": "x"}], {"steps.1.above": "invalid_approval_amount"}),
            ([{"title": "A", "roles": ["owner"], "above": "5"}], {"currency": "invalid_approval_currency"}),
            ([{"title": "A", "roles": ["owner"], "allow_self": True}], {"steps.1": "invalid_approval_step"}),
            ([{"title": "A", "people": [str(stranger.id)]}], {"steps.1.people": "approval_person_not_member"}),
        ]:
            with self.subTest(fields):
                self.wrong(fields, steps)
        self.refused("no_such_approval_kind", self.manage, self.boss_token, "approvals.flow.set",
                     {"subject_type": "test.nothing"}, error=NotFound)

    def test_steps_nobody_could_decide_are_pointed_out(self):
        usual = self.manage(self.boss_token, "approvals.flow.list")["items"][0]
        self.assertEqual((usual["label"], usual["source"], usual["short"]), ("Orders", "usual", []))
        set_ = self.flow([{"title": "Owners", "roles": ["owner"], "needed": 2}, {"title": "M", "roles": ["manager"]}])
        self.assertEqual((set_["source"], set_["short"]), ("here", [1]))
        self.flow([{"title": "Owner", "roles": ["owner"]}])
        self.order()
        asked = self.ask(self.boss)  # the only owner asks
        self.assertEqual(self.manage(self.boss_token, "approvals.request.show", {"id": str(asked["id"])})["short"], [1])

    def test_a_flow_reaches_places_inside_and_a_fixed_one_cannot_be_replaced(self):
        team = self.manage(self.boss_token, "container.child.create", {"kind": "team", "name": "Site"})
        self.flow([{"title": "Owner", "roles": ["owner"]}])
        shown = self.manage(self.boss_token, "approvals.flow.list", place=team)["items"][0]
        self.assertEqual((shown["source"], shown["short"]), ("above", []))
        self.assertEqual(self.flow([], place=team)["source"], "here")
        self.flow([{"title": "Owner", "roles": ["owner"]}], fixed=True)
        shown = self.manage(self.boss_token, "approvals.flow.list", place=team)["items"][0]
        self.assertEqual((shown["source"], shown["fixed"], len(shown["steps"])), ("above", True, 1))
        self.refused("approval_flow_fixed", self.flow, [], place=team)

    # -- who sees what ----------------------------------------------------------------------------------------------
    def test_managers_do_not_set_flows_and_strangers_see_nothing(self):
        with self.assertRaises(Forbidden):
            self.flow([], token=self.ann_token)
        self.order()
        asked = self.ask(self.ann)
        _, token, other = self.owner("Rival")
        with self.assertRaises(Forbidden):
            self.manage(token, "approvals.request.show", {"id": str(asked["id"])})
        self.refused("no_such_approval", self.manage, token, "approvals.request.show", {"id": str(asked["id"])},
                     place=other, error=NotFound)
        self.refused("no_such_approval", self.decide, token, asked, place=other, error=NotFound)
        self.refused("no_such_approval_subject", self.ask, self.ann, place=other, error=NotFound)  # not its order

    def test_staff_who_only_decide_see_only_what_concerns_them(self):
        self.call("authority.role.create", {"code": "finance", "label": "Finance", "audience": "manage",
                                            "permissions": ["approvals.decide"]},
                  token=self.boss_token, container=self.place["id"], audience="manage")
        fay, fay_token = self.staff("Fay", "finance")
        self.order()
        hidden = self.ask(self.ann)
        self.refused("no_such_approval", self.manage, fay_token, "approvals.request.show", {"id": str(hidden["id"])},
                     error=NotFound)
        with self.assertRaises(Forbidden):
            self.manage(fay_token, "approvals.request.list")
        self.flow([{"title": "Money", "roles": ["finance"]}])
        self.order("2")
        seen = self.ask(self.ann, "2")
        self.assertEqual([r["title"] for r in self.manage(fay_token, "approvals.request.waiting")["items"]],
                         ["Order 2"])
        self.assertEqual(self.decide(fay_token, seen)["status"], "approved")
        self.assertEqual(len(self.manage(self.ann_token, "approvals.request.mine")["items"]), 2)
        self.assertEqual(len(self.manage(self.ann_token, "approvals.request.list", {"status": "approved"})["items"]), 1)

    def test_a_person_s_data_is_given_and_their_words_erased(self):
        self.order()
        asked = self.ask(self.ann, note="Mine")
        self.decide(self.ben_token, asked, note="His")
        item = next(x for x in personal_data.all() if x.name == "approvals.requests")
        with system_context(UUID(self.place["id"])) as ctx:
            self.assertEqual(item.export(ctx, self.ann.id)["asked"][0]["note"], "Mine")
            self.assertEqual(item.erase(ctx, self.ben.id), 1)
            found = item.export(ctx, self.ben.id)["decided"][0]
        self.assertEqual((found["answer"], found["note"]), ("approve", ""))
