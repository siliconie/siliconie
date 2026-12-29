from siliconie.kernel import Forbidden, Invalid
from siliconie.kernel.models import OutboxEvent
from siliconie.kernel.testing import KernelTestCase


class Settings(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.platform = self.directory.add("platform")
        self.org = self.directory.add("organisation", parent=self.platform)
        self.team = self.directory.add("team", parent=self.org, isolating=False)
        self.token, self.actor = self.auth.issue()
        for c in (self.platform, self.org, self.team):
            self.grants.grant(self.actor, "kernel.settings.change", c)
            self.grants.grant(self.actor, "kernel.settings.read", c)

    def set(self, container, key, value, locked=False):
        return self.call("kernel.settings.set", {"key": key, "value": value, "locked": locked},
                         token=self.token, container=container).data

    def show(self, container, prefix="sample"):
        rows = self.call("kernel.settings.show", {"prefix": prefix}, token=self.token, container=container).data
        return {r["key"]: r for r in rows}

    def test_defaults_come_from_the_package(self):
        rows = self.show(self.team)
        self.assertEqual(rows["sample.greeting"]["value"], "hello")
        self.assertIsNone(rows["sample.greeting"]["source"])
        self.assertEqual(rows["sample.session"]["value"], 86400)

    def test_each_setting_says_how_to_edit_it(self):
        row = self.show(self.team)["sample.greeting"]
        self.assertEqual((row["type"], row["default"], row["scope"]), ("text", "hello", "container"))
        self.assertTrue(row["label"])

    def test_the_nearest_value_wins(self):
        self.set(self.platform, "sample.greeting", "karibu")
        self.set(self.org, "sample.greeting", "habari")
        self.assertEqual(self.show(self.team)["sample.greeting"]["value"], "habari")
        self.assertEqual(self.show(self.team)["sample.greeting"]["source"], str(self.org.id))
        self.assertEqual(self.show(self.platform)["sample.greeting"]["value"], "karibu")

    def test_a_lock_stops_containers_below(self):
        self.set(self.org, "sample.max_notes", 20, locked=True)
        with self.assertRaises(Forbidden):
            self.set(self.team, "sample.max_notes", 50)
        row = self.show(self.team)["sample.max_notes"]
        self.assertEqual((row["value"], row["locked_by"]), (20, str(self.org.id)))

    def test_platform_settings_only_at_the_root(self):
        with self.assertRaises(Invalid):
            self.set(self.org, "sample.maintenance", True)
        self.set(self.platform, "sample.maintenance", True)

    def test_values_are_validated(self):
        with self.assertRaises(Invalid) as caught:
            self.set(self.org, "sample.max_notes", 500)
        self.assertEqual(caught.exception.fields, {"value": "too_large"})
        with self.assertRaises(Invalid):
            self.set(self.org, "sample.nothing", 1)
        self.assertEqual(self.set(self.org, "sample.session", "2h")["value"], 7200)
        with self.assertRaises(Invalid):
            self.set(self.org, "sample.session", "90d")

    def test_unset_returns_to_the_inherited_value(self):
        self.set(self.org, "sample.greeting", "habari")
        self.call("kernel.settings.unset", {"key": "sample.greeting"}, token=self.token, container=self.org)
        self.assertEqual(self.show(self.org)["sample.greeting"]["value"], "hello")

    def test_a_change_is_an_event(self):
        self.set(self.org, "sample.greeting", "habari")
        event = OutboxEvent.objects.get(name="kernel.setting.changed")
        self.assertEqual(event.payload["key"], "sample.greeting")

    def test_values_are_cached_until_changed(self):
        from siliconie.kernel.models import SettingValue
        from siliconie.kernel.settings import changed, resolve

        self.set(self.org, "sample.greeting", "habari")
        self.assertEqual(resolve("sample.greeting", self.team), "habari")
        SettingValue.objects.filter(key="sample.greeting").update(value="behind the cache's back")
        self.assertEqual(resolve("sample.greeting", self.team), "habari")
        changed("sample.greeting")
        self.assertEqual(resolve("sample.greeting", self.team), "behind the cache's back")

    def test_cache_keys_start_with_the_container(self):
        from siliconie.kernel.builtins import cache_key

        self.assertTrue(cache_key(self.org, "setting", "x").startswith(str(self.org.id) + ":"))

    def test_changing_needs_permission(self):
        token, _ = self.auth.issue()
        with self.assertRaises(Forbidden):
            self.call("kernel.settings.set", {"key": "sample.greeting", "value": "x"}, token=token,
                      container=self.org)


class PersonalSettings(KernelTestCase):
    """A personal setting: each person may set their own value, for the platform or one container."""

    def setUp(self):
        super().setUp()
        self.platform = self.directory.add("platform")
        self.org = self.directory.add("organisation", parent=self.platform)
        self.admin_token, self.admin = self.auth.issue()
        self.token, self.person = self.auth.issue()
        for c in (self.platform, self.org):
            self.grants.grant(self.admin, "kernel.settings.change", c)
            self.grants.grant(self.admin, "kernel.settings.read", c)
            self.grants.grant(self.person, "kernel.settings.mine", c)

    def mine(self, container):
        rows = self.call("kernel.settings.mine", {"prefix": "sample"}, token=self.token, container=container).data
        return {r["key"]: r for r in rows}

    def set_mine(self, container, value, everywhere=True):
        return self.call("kernel.settings.set_mine", {"key": "sample.theme", "value": value,
                                                      "everywhere": everywhere},
                         token=self.token, container=container).data

    def test_only_personal_settings_are_listed_and_set(self):
        self.assertEqual(list(self.mine(self.org)), ["sample.theme"])
        with self.assertRaises(Invalid):
            self.call("kernel.settings.set_mine", {"key": "sample.greeting", "value": "hi"}, token=self.token,
                      container=self.org)

    def test_my_own_value_wins_over_the_containers(self):
        from siliconie.kernel.settings import resolve

        self.call("kernel.settings.set", {"key": "sample.theme", "value": "dark"}, token=self.admin_token,
                  container=self.platform)
        self.assertEqual(self.mine(self.org)["sample.theme"]["value"], "dark")
        row = self.set_mine(self.org, "light")
        self.assertEqual((row["value"], row["mine"], row["everywhere"]), ("light", True, True))
        self.assertEqual(resolve("sample.theme", self.org, actor=self.person), "light")
        self.assertEqual(resolve("sample.theme", self.org, actor=self.admin), "dark")  # others keep the default
        self.assertEqual(resolve("sample.theme", self.org), "dark")

    def test_a_value_for_one_container_beats_the_platform_wide_one(self):
        from siliconie.kernel.settings import resolve

        self.set_mine(self.org, "dark")
        self.set_mine(self.org, "light", everywhere=False)
        self.assertEqual(resolve("sample.theme", self.org, actor=self.person), "light")
        self.assertEqual(resolve("sample.theme", self.platform, actor=self.person), "dark")
        self.call("kernel.settings.unset_mine", {"key": "sample.theme", "everywhere": False}, token=self.token,
                  container=self.org)
        self.assertEqual(resolve("sample.theme", self.org, actor=self.person), "dark")

    def test_a_lock_holds_for_everyone(self):
        from siliconie.kernel.settings import resolve

        self.set_mine(self.org, "dark")
        self.call("kernel.settings.set", {"key": "sample.theme", "value": "light", "locked": True},
                  token=self.admin_token, container=self.platform)
        self.assertEqual(resolve("sample.theme", self.org, actor=self.person), "light")
        with self.assertRaises(Forbidden):
            self.set_mine(self.org, "dark")

    def test_values_are_cleaned_and_checked(self):
        with self.assertRaises(Invalid):
            self.set_mine(self.org, "pink")
        with self.assertRaises(Invalid) as caught:
            self.set_mine(self.org, "night")
        self.assertEqual(caught.exception.fields, {"value": "not_yet"})

    def test_staff_see_someones_choices(self):
        self.set_mine(self.org, "dark")
        rows = self.call("kernel.settings.of_actor", {"actor": str(self.person.id), "prefix": "sample"},
                         token=self.admin_token, container=self.org).data
        self.assertEqual((rows[0]["value"], rows[0]["mine"]), ("dark", True))
