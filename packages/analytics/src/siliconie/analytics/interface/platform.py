"""Analytics for the platform's staff (``platform``): reports, exports for analysts, and experiments."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from siliconie.kernel import Context, command, query

from ..application import experiments, reports
from ..application.ports import refusals, store

PLATFORM = ["platform"]
REPORT = "analytics.platform"
EXPERIMENT = "analytics.experiment"
PERMISSIONS = [REPORT, EXPERIMENT]


@dataclass
class Days:
    days: int = 30


@query("analytics.platform.report", permission=REPORT, audiences=PLATFORM)
def platform_report(ctx: Context, data: Days) -> dict[str, Any]:
    """The platform's last days: traffic, devices and pages, a funnel, the most seen and bought things, searches,
    and how many people came back in later weeks. Bots are counted apart."""
    return reports.platform(data.days)


@dataclass
class Export:
    what: str = "items"  # items or searches
    days: int = 30
    offset: int = 0
    limit: int = 1000


@query("analytics.export", permission=REPORT, audiences=PLATFORM)
def export(ctx: Context, data: Export) -> dict[str, Any]:
    """Daily rows for analysts, per thing or per search. Rolled up, never raw events, and never a person."""
    return reports.export(data.what, data.days, max(0, data.offset), max(1, min(data.limit, 5000)))


def _experiment(x: Any) -> dict[str, Any]:
    return {"id": x.id, "code": x.code, "name": x.name, "variants": x.variants, "active": x.active,
            "created_at": x.created_at}


@dataclass
class Nothing:
    pass


@query("analytics.experiment.list", permission=EXPERIMENT, audiences=PLATFORM)
def experiment_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"experiments": [_experiment(x) for x in store().experiments.all()]}


@dataclass
class Start:
    code: str
    variants: list[dict[str, Any]] = field(default_factory=list)  # [{"code": "a", "weight": 50}, ...]
    name: str = ""


@command("analytics.experiment.start", permission=EXPERIMENT, audiences=PLATFORM)
def experiment_start(ctx: Context, data: Start) -> dict[str, Any]:
    """Start an experiment. Browsers ask which version to show, and send an ``exposure`` event when they show it."""
    with refusals():
        return _experiment(experiments.start(ctx, data.code, data.name, data.variants))


@dataclass
class ByCode:
    code: str
    days: int = 30


@command("analytics.experiment.end", permission=EXPERIMENT, audiences=PLATFORM)
def experiment_end(ctx: Context, data: ByCode) -> dict[str, Any]:
    with refusals():
        return _experiment(experiments.end(ctx, data.code))


@query("analytics.experiment.results", permission=EXPERIMENT, audiences=PLATFORM)
def experiment_results(ctx: Context, data: ByCode) -> dict[str, Any]:
    """How many saw each version, and how many of them bought something afterwards."""
    with refusals():
        return experiments.results(data.code, max(1, min(data.days, 90)))


OPERATIONS = [platform_report, export, experiment_list, experiment_start, experiment_end, experiment_results]
