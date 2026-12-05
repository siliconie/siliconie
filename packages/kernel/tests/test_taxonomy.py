from django.test import SimpleTestCase

from siliconie.kernel import ConfigurationError
from siliconie.kernel.describe import describe
from siliconie.kernel.packages import Manifest, about, install, installed
from siliconie.kernel.taxonomy import check, codes, label, tree


def ok(**changes):
    values = {"summary": "Collect school fees.", "tier": "domain",
              "categories": ["sectors.education", "payments.mobile_money"], "tags": ["tz", "ussd"],
              "links": {"source": "https://example.com/fees"}}
    values.update(changes)
    return check("school_fees", **values)


class Taxonomy(SimpleTestCase):
    def test_the_tree(self):
        self.assertIn("payments.mobile_money", codes())
        self.assertIn("payments", codes())
        self.assertEqual(label("payments.mobile_money"), "Payments: Mobile money")
        self.assertTrue(all(node["children"] for node in tree()))

    def test_a_tidy_description_passes(self):
        self.assertEqual(ok(), ("domain", ["sectors.education", "payments.mobile_money"], ["tz", "ussd"]))
        self.assertEqual(check("bare", summary="", tier="", categories=(), tags=(), links={}), ("", [], []))

    def test_untidy_descriptions_are_refused(self):
        for changes in ({"tier": "app"}, {"tier": "core"}, {"tier": "kernel"},
                        {"categories": ["payments.crypto"]}, {"categories": ["a.b", "c.d", "e.f", "g.h"]},
                        {"categories": ["payments", "payments"]},
                        {"tags": ["Upper"]}, {"tags": ["x"]}, {"tags": ["a b"]}, {"tags": [f"t{i}" for i in range(11)]},
                        {"tags": ["mobile-money"]}, {"tags": ["payments"]},
                        {"summary": "x" * 121}, {"summary": "two\nlines"},
                        {"links": {"source": "http://example.com"}}, {"links": {"chat": "https://example.com"}}):
            with self.subTest(changes=changes), self.assertRaises(ConfigurationError):
                ok(**changes)

    def test_only_the_framework_is_core(self):
        self.assertEqual(check("identity", summary="", tier="core", categories=(), tags=(), links={})[0], "core")
        with self.assertRaises(ConfigurationError):
            check("identity", summary="", tier="kernel", categories=(), tags=(), links={})

    def test_install_checks_it_and_about_hides_the_version(self):
        with self.assertRaises(ConfigurationError):
            install(Manifest("fees_bad", "1.0", tier="core"))
        found = about(installed["kernel"])
        self.assertEqual(found["tier"], "kernel")
        self.assertNotIn("version", found)
        self.assertIn("version", about(installed["kernel"], version=True))
        self.assertEqual(found["categories"][0], {"code": "foundation.runtime", "label": "Foundation: Runtime"})

    def test_describe_lists_packages(self):
        self.assertIn("kernel", [p["name"] for p in describe(["kernel"])["packages"]])
