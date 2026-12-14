"""The tests every kind of actor passes, at any depth. A kind's package mixes ``ActorConformance`` into a Django
test case and names its type; a kind whose ``on_create`` needs data gives it in ``data()``:

    from django.test import TestCase
    from siliconie.actor.conformance import ActorConformance

    class DeviceConforms(ActorConformance, TestCase):
        subtype = "device"

        def data(self):
            return {"serial": "TRK-0001"}

It runs the kernel's type checks (declared under ``actor``, can be made, supplies its hooks and traits), then
makes, shows, renames, archives, restores and erases an actor of the kind through the base, the way every other
package will.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, types
from siliconie.kernel.conformance import TypeConformance
from siliconie.kernel.isolation import system_context

from .application.events import ActorCreated
from .application.kinds import HOOKS
from .interface import api


class ActorConformance(TypeConformance):
    base = "actor"

    def data(self) -> dict[str, Any]:
        """The kind's own part of a new actor, as its ``on_create`` hook takes it."""
        return {}

    def made(self, name: str = "Conformance", **kw: Any) -> api.ActorSummary:
        with system_context():
            return api.create(self.subtype, name, data=self.data(), **kw)

    def test_kind_says_whether_it_signs_in(self) -> None:
        self.assertIsInstance(self.hook(HOOKS).can_sign_in(), bool)  # type: ignore[attr-defined]

    def test_kind_is_made_through_the_base(self) -> None:
        made = self.made("Asha")
        found = api.actor(made.id)
        self.assertEqual((found.kind, found.display_name, found.active),  # type: ignore[attr-defined,union-attr]
                         (self.subtype, "Asha", True))
        self.assertIn(self.subtype, api.kinds())  # type: ignore[attr-defined]
        self.assertEqual(api.can_sign_in(made.id), self.hook(HOOKS).can_sign_in())  # type: ignore[attr-defined]

    def test_kind_keeps_an_id_it_is_given(self) -> None:
        wanted = UUID("01900000-0000-7000-8000-00000000c0de")
        self.assertEqual(self.made(actor_id=wanted).id, wanted)  # type: ignore[attr-defined]

    def test_kind_announces_itself_as_an_actor_created(self) -> None:
        from siliconie.kernel.events import events

        made = self.made()
        with system_context():
            from .application.ports import store

            announced = self.hook(HOOKS).created(store().actors.get(made.id))
        self.assertIsInstance(announced, ActorCreated)  # type: ignore[attr-defined]
        self.assertIn("actor.created", events.lineage(announced.event_name))  # type: ignore[attr-defined]
        self.assertEqual((announced.actor, announced.kind), (made.id, self.subtype))  # type: ignore[attr-defined]

    def test_kind_describes_only_the_actors_asked_for(self) -> None:
        made = self.made()
        described = self.hook(HOOKS).describe([made.id])
        self.assertTrue(set(described) <= {made.id})  # type: ignore[attr-defined]
        for part in described.values():
            self.assertIsInstance(part, dict)  # type: ignore[attr-defined]
        self.assertIsInstance(api.details(made.id), dict)  # type: ignore[attr-defined]

    def test_kind_shares_one_handle_namespace(self) -> None:
        made = self.made(handle="conformance_one")
        self.assertEqual(api.holder_of("@Conformance_One").id, made.id)  # type: ignore[attr-defined,union-attr]
        other = next(k for k in api.kinds() if k != self.subtype) if len(api.kinds()) > 1 else self.subtype
        with system_context():
            with self.assertRaises(Conflict):  # type: ignore[attr-defined]
                api.create(other, "Other", handle="conformance_one",
                           data=self.data() if other == self.subtype else {})

    def test_kind_can_be_renamed_archived_and_restored(self) -> None:
        made = self.made()
        with system_context():
            self.assertEqual(api.update(made.id, display_name="Renamed").display_name,  # type: ignore[attr-defined]
                             "Renamed")
            self.assertFalse(api.archive(made.id).active)  # type: ignore[attr-defined]
            self.assertTrue(api.archive(made.id, False).active)  # type: ignore[attr-defined]

    def test_kind_erases_and_keeps_the_id(self) -> None:
        from .application import personal

        made = self.made("Asha", handle="conformance_two")
        with system_context() as ctx:
            self.assertEqual(personal.export(ctx, made.id)["kind"], self.subtype)  # type: ignore[attr-defined]
            self.assertEqual(personal.erase(ctx, made.id), 1)  # type: ignore[attr-defined]
        found = api.actor(made.id)
        self.assertEqual((found.display_name, found.handle, found.active),  # type: ignore[attr-defined,union-attr]
                         ("", None, False))
        self.assertTrue(types.is_a(found.kind, "actor"))  # type: ignore[attr-defined,union-attr]
