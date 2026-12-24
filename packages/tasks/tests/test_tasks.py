from contextlib import ExitStack
from datetime import date, timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.tasks.application.ports import Scope

from support import TasksTestCase


class Layers(LayerTests):
    package = "siliconie.tasks"


class Attacks(AttackTests):
    packages = ["tasks"]


@plugin("boards")
class Boards(Scope):
    """A stand-in for a package whose things hold tasks: a board with its own members."""

    kinds = ("test.board",)

    def __init__(self):
        self.boards = {}  # id -> (place, readers, writers)

    def place_of(self, kind, thing):
        return self.boards.get(thing, (None,))[0]

    def may(self, kind, thing, person, write):
        place, readers, writers = self.boards.get(thing, (None, set(), set()))
        return person in writers or (not write and person in readers)

    def people(self, kind, thing):
        place, readers, writers = self.boards.get(thing, (None, set(), set()))
        return [*readers, *writers]


class TaskTests(TasksTestCase):
    def setUp(self):
        super().setUp()
        self.scope = Boards()
        stack = ExitStack()
        stack.enter_context(registry.use("tasks.scope", self.scope))
        self.addCleanup(stack.close)
        self.boss, self.shop = self.owner("Boss")
        self.asha = self.person("Asha")
        self.join(self.asha, self.shop)

    def manage(self, op, data=None):
        return self.call(f"tasks.{op}", data, self.boss, self.shop)

    def member(self, op, data=None, who=None):
        return self.call(f"tasks.{op}", data, who or self.asha, self.shop, audience="member")

    def test_a_task_moves_along_with_its_checklist_and_its_people_are_told(self):
        t = self.manage("task.create", {"title": "Stock the shelves", "assignees": [str(self.asha.id)],
                                        "checklist": ["Rice", {"text": "Sugar"}], "tags": ["Store", "store"],
                                        "due_on": (date.today() + timedelta(days=5)).isoformat()})
        self.assertEqual((t["status"], t["checklist_total"], t["tags"]), ("todo", 2, ["store"]))
        self.assertTrue(Notification.objects.filter(recipient_id=self.asha.id,
                                                    title__startswith="New task for you").exists())
        self.assertTrue(Job.objects.filter(operation="tasks.task.remind").exists())

        mine = self.member("mine.list", {"status": "open"})["items"]
        self.assertEqual([x["id"] for x in mine], [t["id"]])
        items = t["checklist"]
        items[0]["done"] = True
        moved = self.member("work.update", {"id": t["id"], "status": "doing", "checklist": items})
        self.assertEqual((moved["status"], moved["checklist_done"]), ("doing", 1))
        self.assertEqual(moved["checklist"][0]["id"], items[0]["id"])  # items keep their ids
        with self.assertRaises(Conflict):  # people doing a task can't change what it is
            self.member("work.update", {"id": t["id"], "title": "Something else"})

        done = self.member("work.update", {"id": t["id"], "status": "done"})
        self.assertIsNotNone(done["completed_at"])
        self.assertTrue(Notification.objects.filter(recipient_id=self.boss.id, title__startswith="Done").exists())
        stranger = self.person("Stranger")
        self.join(stranger, self.shop)
        with self.assertRaises(NotFound):
            self.member("work.show", {"id": t["id"]}, stranger)

    def test_waiting_tasks_and_open_subtasks_hold_a_task_back_and_loops_are_refused(self):
        paint = self.manage("task.create", {"title": "Paint"})
        dry = self.manage("task.create", {"title": "Let it dry"})
        self.manage("task.link", {"id": dry["id"], "needs": paint["id"]})
        with self.assertRaises(Invalid) as loop:
            self.manage("task.link", {"id": paint["id"], "needs": dry["id"]})
        self.assertEqual(loop.exception.fields, {"needs": "task_loop"})
        with self.assertRaises(Conflict) as waiting:
            self.manage("task.update", {"id": dry["id"], "status": "done"})
        self.assertEqual(waiting.exception.code, "waiting_on_other_tasks")

        sub = self.manage("task.create", {"title": "Buy brushes", "parent": paint["id"]})
        with self.assertRaises(Conflict) as open_under:
            self.manage("task.update", {"id": paint["id"], "status": "done"})
        self.assertEqual(open_under.exception.code, "subtasks_open")
        self.manage("task.update", {"id": sub["id"], "status": "done"})
        self.manage("task.update", {"id": paint["id"], "status": "done"})
        self.assertEqual(self.manage("task.update", {"id": dry["id"], "status": "done"})["status"], "done")
        with self.assertRaises(Conflict):
            self.manage("task.remove", {"id": paint["id"]})

        a = self.manage("task.create", {"title": "A"})
        b = self.manage("task.create", {"title": "B", "parent": a["id"]})
        c = self.manage("task.create", {"title": "C", "parent": b["id"]})
        with self.assertRaises(Invalid) as deep:
            self.manage("task.create", {"title": "D", "parent": c["id"]})
        self.assertEqual(deep.exception.fields, {"parent": "too_deep"})

    def test_people_in_a_board_see_and_change_its_tasks_and_others_cannot(self):
        board = self.id_of(self.shop)  # any id will do as the board's
        reader = self.person("Reader")
        self.scope.boards[board] = (self.id_of(self.shop), {reader.id}, {self.asha.id})
        made = self.member("work.create", {"title": "Plan the launch", "scope_kind": "test.board",
                                           "scope_id": str(board), "assignees": [str(reader.id)]})
        self.assertEqual(made["assignees"][0]["name"], "Reader")  # the board's people can be given its tasks
        columns = self.member("work.board", {"scope_kind": "test.board", "scope_id": str(board)}, reader)
        self.assertEqual([c["status"] for c in columns["columns"]][:2], ["todo", "doing"])
        self.assertEqual(columns["columns"][0]["tasks"][0]["title"], "Plan the launch")
        with self.assertRaises(Conflict):
            self.member("work.create", {"title": "Mine", "scope_kind": "test.board", "scope_id": str(board)},
                        self.person("Nobody"))
        with self.assertRaises(Invalid) as scope:
            self.member("work.create", {"title": "X", "scope_kind": "test.unknown", "scope_id": str(board)})
        self.assertEqual(scope.exception.fields, {"scope_id": "no_such_scope"})
        with self.assertRaises(Conflict):  # outside a scope, only staff add tasks
            self.member("work.create", {"title": "Loose"})

    def test_time_is_logged_and_kept(self):
        t = self.manage("task.create", {"title": "Count stock", "assignees": [str(self.asha.id)],
                                        "estimate_hours": "2"})
        self.member("work.log", {"task": t["id"], "minutes": 90, "note": "Front room"})
        self.manage("time.log", {"task": t["id"], "minutes": 30, "person": str(self.asha.id)})
        shown = self.manage("task.show", {"id": t["id"]})
        self.assertEqual((shown["minutes"], len(shown["time"])), (120, 2))
        with self.assertRaises(Invalid) as ahead:
            self.member("work.log", {"task": t["id"], "minutes": 10,
                                     "on": (date.today() + timedelta(days=5)).isoformat()})
        self.assertEqual(ahead.exception.fields, {"on": "day_in_future"})
        with self.assertRaises(Conflict) as kept:
            self.manage("task.remove", {"id": t["id"]})
        self.assertEqual(kept.exception.code, "task_has_time")

        from siliconie.tasks.application import personal

        self.assertEqual(len(personal.export(None, self.asha.id)["time"]), 2)
        self.assertEqual(personal.erase(None, self.asha.id), 1)

    def test_the_day_before_its_due_its_people_are_reminded(self):
        t = self.manage("task.create", {"title": "Pay rent", "assignees": [str(self.asha.id)],
                                        "due_on": (timezone.now().date() + timedelta(days=3)).isoformat()})
        Job.objects.filter(operation="tasks.task.remind").update(run_at=timezone.now())
        self.settle()
        self.assertTrue(Notification.objects.filter(recipient_id=self.asha.id,
                                                    title__startswith="Due tomorrow").exists())
        overdue = self.manage("task.create", {"title": "Late", "due_on": "2020-01-01"})
        self.assertEqual([x["id"] for x in self.manage("task.list", {"overdue": True, "status": "open"})["items"]],
                         [overdue["id"]])
        self.assertEqual(t["status"], "todo")
