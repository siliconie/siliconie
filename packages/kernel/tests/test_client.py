from siliconie.kernel import ANONYMOUS, Invalid, registry
from siliconie.kernel.testing import KernelTestCase, RefuseAuthorizer


class ClientContract(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.token, self.actor = self.auth.issue()
        for p in ("sample.note.read", "sample.note.create", "kernel.capabilities.read"):
            self.grants.grant(self.actor, p, self.org)

    def notes(self, n):
        for i in range(n):
            self.call("sample.note.create", {"title": f"n{i}"}, token=self.token, container=self.org)

    def page(self, data=None, container=None):
        return self.call("sample.note.list", data or {}, token=self.token, container=container or self.org).data

    def test_lists_are_paged_oldest_first(self):
        self.notes(5)
        first = self.page({"limit": 2})
        self.assertEqual([n["title"] for n in first["items"]], ["n0", "n1"])
        second = self.page({"limit": 2, "cursor": first["next"]})
        third = self.page({"limit": 2, "cursor": second["next"]})
        self.assertEqual([n["title"] for n in second["items"] + third["items"]], ["n2", "n3", "n4"])
        self.assertIsNone(third["next"])

    def test_a_cursor_cannot_be_altered_or_moved(self):
        self.notes(3)
        cursor = self.page({"limit": 1})["next"]
        last, _, signature = cursor.partition("~")
        other_id = str(self.page()["items"][-1]["id"])
        for bad in (f"{other_id}~{signature}", "garbage", f"{last}~"):
            with self.subTest(cursor=bad):
                with self.assertRaises(Invalid) as caught:
                    self.page({"cursor": bad})
                self.assertEqual(caught.exception.fields, {"cursor": "invalid"})
        elsewhere = self.directory.add()
        self.grants.grant(self.actor, "sample.note.read", elsewhere)
        with self.assertRaises(Invalid):
            self.page({"cursor": cursor}, container=elsewhere)

    def test_page_size_is_bounded(self):
        for limit in (0, 201):
            with self.assertRaises(Invalid):
                self.page({"limit": limit})

    def test_records_say_what_the_actor_may_do(self):
        self.notes(1)
        self.assertEqual(self.page()["items"][0]["can"], [])
        self.grants.grant(self.actor, "sample.note.delete", self.org)
        self.assertEqual(self.page()["items"][0]["can"], ["delete"])
        with registry.use("kernel.authorizer", self.grants, RefuseAuthorizer("sample.note.delete")):
            self.assertEqual(self.page()["items"][0]["can"], [])

    def test_the_package_list_says_which_can_be_licensed(self):
        listed = self.call("kernel.packages.list", token=self.token, container=self.org).data["packages"]
        got = {p["name"]: p for p in listed}
        self.assertFalse(got["kernel"]["licensable"])
        self.assertTrue(got["sample"]["licensable"])

    def test_capabilities_list_what_will_work_here(self):
        got = self.call("kernel.capabilities", token=self.token, container=self.org).data
        names = [c["operation"] for c in got]
        self.assertEqual(names, ["kernel.capabilities", "kernel.operations.describe", "kernel.packages.list",
                                 "sample.note.create", "sample.note.list"])
        self.assertEqual(got[3]["kind"], "command")

    def test_capabilities_leave_out_internal_operations_and_disabled_packages(self):
        self.grants.grant(self.actor, "kernel.delivery.dispatch", self.org)
        names = [c["operation"] for c in self.call("kernel.capabilities", token=self.token, container=self.org).data]
        self.assertNotIn("kernel.delivery.dispatch", names)
        self.grants.grant(self.actor, "kernel.settings.change", self.org)
        self.call("kernel.settings.set", {"key": "kernel.packages.disabled", "value": ["sample"]},
                  token=self.token, container=self.org)
        names = [c["operation"] for c in self.call("kernel.capabilities", token=self.token, container=self.org).data]
        self.assertEqual(names, ["kernel.capabilities", "kernel.operations.describe", "kernel.packages.list",
                                 "kernel.settings.set", "kernel.settings.unset"])

    def test_anonymous_callers_see_only_anonymous_operations(self):
        self.grants.grant(ANONYMOUS, "kernel.capabilities.read", self.org)
        self.grants.grant(ANONYMOUS, "sample.ping", self.org)
        self.grants.grant(ANONYMOUS, "sample.note.read", self.org)
        names = [c["operation"] for c in self.call("kernel.capabilities", container=self.org).data]
        self.assertEqual(names, ["kernel.capabilities", "kernel.operations.describe", "kernel.packages.list",
                                 "sample.ping"])


class PagingFromAFunction(KernelTestCase):
    def test_page_of_walks_any_source(self):
        from siliconie.kernel import Page, page_of
        from siliconie.kernel.ids import new_id
        from siliconie.kernel.isolation import system_context

        class Row:
            def __init__(self, i):
                self.id = i

        rows = sorted((Row(str(new_id())) for _ in range(5)), key=lambda r: r.id)  # a source in id order

        def fetch(after, limit):
            return [r for r in rows if after is None or r.id > after][:limit]

        with system_context() as ctx:
            first = page_of(ctx, fetch, Page(limit=2), lambda r: r.id)
            second = page_of(ctx, fetch, Page(limit=2, cursor=first["next"]), lambda r: r.id)
            last = page_of(ctx, fetch, Page(limit=2, cursor=second["next"]), lambda r: r.id)
        self.assertEqual(first["items"] + second["items"] + last["items"], [r.id for r in rows])
        self.assertIsNone(last["next"])
