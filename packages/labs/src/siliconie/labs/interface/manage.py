"""Labs (``manage``): the lab keeps its test catalogue and works through orders; clinicians order tests at the
visit they are seeing and read results."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import testing
from ..application.ports import refusals
from . import shapes

MANAGE = ["manage"]
ORDER, LAB, CATALOGUE = "labs.order", "labs.work", "labs.catalogue"
PERMISSIONS = [ORDER, LAB, CATALOGUE]
TEST_FIELDS = ("code", "name", "sample", "kind", "unit", "low", "high", "critical_low", "critical_high", "answers",
               "abnormal", "active")


@dataclass
class TestSet:
    id: UUID | None = None  # none: a new test
    code: str | None = None
    name: str | None = None
    sample: str | None = None  # blood, urine, stool, sputum, swab, csf, tissue or other
    kind: str | None = None  # number (against a range) or text (one of the answers)
    unit: str | None = None
    low: float | None = None
    high: float | None = None
    critical_low: float | None = None
    critical_high: float | None = None
    answers: list[str] | None = None
    abnormal: list[str] | None = None
    active: bool | None = None


@command("labs.test.set", permission=CATALOGUE, audiences=MANAGE)
def test_set(ctx: Context, data: TestSet) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in TEST_FIELDS if getattr(data, k) is not None}
        return shapes.test(testing.set_test(ctx, data.id, given))


@dataclass
class Tests:
    all: bool = False


@query("labs.test.list", permission=ORDER, audiences=MANAGE)
def test_list(ctx: Context, data: Tests) -> dict[str, Any]:
    return {"items": [shapes.test(t) for t in testing.tests(ctx, all_of_them=data.all)]}


@dataclass
class Order:
    visit: UUID
    tests: list[str] = field(default_factory=list)  # test codes
    urgent: bool = False
    note: str = ""


@command("labs.order.create", permission=ORDER, audiences=MANAGE)
def order_create(ctx: Context, data: Order) -> dict[str, Any]:
    with refusals():
        return shapes.order(testing.order(ctx, data.visit, data.tests, urgent=data.urgent, note=data.note))


@dataclass
class Nothing:
    pass


@query("labs.worklist", permission=LAB, audiences=MANAGE)
def order_worklist(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Orders still to finish: urgent first, then oldest."""
    return {"items": [shapes.order(o) for o in testing.worklist(ctx)]}


@dataclass
class Collect:
    id: UUID
    sample_number: str


@command("labs.order.collect", permission=LAB, audiences=MANAGE)
def order_collect(ctx: Context, data: Collect) -> dict[str, Any]:
    with refusals():
        return shapes.order(testing.collect(ctx, data.id, data.sample_number))


@dataclass
class Enter:
    id: UUID
    results: dict = field(default_factory=dict)  # {"HB": "11.2", "MRDT": {"value": "positive", "comment": ""}}


@command("labs.order.results", permission=LAB, audiences=MANAGE)
def order_results(ctx: Context, data: Enter) -> dict[str, Any]:
    with refusals():
        return shapes.order(testing.enter(ctx, data.id, data.results))


@dataclass
class One:
    id: UUID


@command("labs.order.release", permission=LAB, audiences=MANAGE)
def order_release(ctx: Context, data: One) -> dict[str, Any]:
    """Check someone else's results and release them to the clinician and patient."""
    with refusals():
        return shapes.order(testing.release(ctx, data.id))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("labs.order.cancel", permission=ORDER, audiences=MANAGE)
def order_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return shapes.order(testing.cancel(ctx, data.id, data.reason))


@query("labs.order.show", permission=ORDER, audiences=MANAGE)
def order_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.order(testing.show(ctx, data.id))


@dataclass
class Patient:
    patient: UUID


@query("labs.history", permission=ORDER, audiences=MANAGE)
def order_history(ctx: Context, data: Patient) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.order(o) for o in testing.of_patient(ctx, data.patient)]}


OPERATIONS = [test_set, test_list, order_create, order_worklist, order_collect, order_results, order_release,
              order_cancel, order_show, order_history]
