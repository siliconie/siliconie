from django.test import SimpleTestCase, override_settings

from siliconie.kernel.layers import check_source, layer_of
from siliconie.kernel.vault import digest

P = "siliconie.shop"


def reasons(module, source, is_package=False):
    return [v.reason for v in check_source(P, module, source, is_package=is_package)]


class LayerRules(SimpleTestCase):
    def test_layer_of(self):
        self.assertEqual(layer_of(P, "siliconie.shop.domain.cart"), "domain")
        self.assertEqual(layer_of(P, "siliconie.shop.manifest"), "root")
        self.assertEqual(layer_of(P, "siliconie.shop"), "root")

    def test_the_domain_keeps_to_the_standard_library(self):
        ok = "import re\nfrom dataclasses import dataclass\nfrom __future__ import annotations\nfrom .rules import x\n"
        self.assertEqual(reasons(f"{P}.domain.cart", ok), [])
        for bad in ("from django.db import models", "from siliconie.kernel import Invalid",
                    "from ..application import use", "from siliconie.identity.interface import read_api",
                    "import argon2"):
            self.assertEqual(len(reasons(f"{P}.domain.cart", bad)), 1, bad)

    def test_dependencies_point_inward(self):
        self.assertEqual(reasons(f"{P}.application.orders",
                                 "from ..domain import cart\nfrom siliconie.kernel import command"), [])
        self.assertTrue(reasons(f"{P}.application.orders", "from ..infrastructure import repos"))
        self.assertTrue(reasons(f"{P}.application.orders", "from ..interface import ops"))
        self.assertTrue(reasons(f"{P}.application.orders", "from django.db import transaction"))
        self.assertEqual(reasons(f"{P}.infrastructure.repos",
                                 "from django.db import models\nfrom ..application import ports"), [])
        self.assertTrue(reasons(f"{P}.infrastructure.repos", "from ..interface import ops"))
        self.assertEqual(reasons(f"{P}.interface.ops",
                                 "from ..application import orders\nfrom siliconie.kernel import query"), [])
        self.assertTrue(reasons(f"{P}.interface.ops", "from ..infrastructure.models import Order"))

    def test_layers_cannot_reach_the_wiring_but_the_wiring_reaches_everything(self):
        self.assertTrue(reasons(f"{P}.application.orders", "from ..manifest import SETTINGS"))
        self.assertTrue(reasons(f"{P}.application.orders", f"from {P} import models"))
        self.assertEqual(reasons(f"{P}.manifest", "from .interface import ops\nfrom .infrastructure import models"), [])

    def test_relative_imports_in_a_package_init(self):
        self.assertEqual(reasons(f"{P}.domain", "from . import cart\nfrom .cart import Cart", is_package=True), [])
        self.assertTrue(reasons(f"{P}.domain", "from ..application import x", is_package=True))

    def test_other_packages_only_through_their_interface(self):
        self.assertEqual(reasons(f"{P}.application.orders", "from siliconie.identity.interface import people"), [])
        self.assertTrue(reasons(f"{P}.application.orders",
                                "from siliconie.identity.infrastructure.models import Person"))
        self.assertTrue(reasons(f"{P}.manifest", "from siliconie.identity import models"))


class Digest(SimpleTestCase):
    def test_keyed_by_purpose_and_secret(self):
        a = digest("shop.token", "abc")
        self.assertEqual(a, digest("shop.token", b"abc"))
        self.assertNotEqual(a, digest("shop.code", "abc"))
        with override_settings(SECRET_KEY="another secret key for this test only"):
            self.assertNotEqual(a, digest("shop.token", "abc"))
        with self.assertRaises(ValueError):
            digest("nodot", "abc")
