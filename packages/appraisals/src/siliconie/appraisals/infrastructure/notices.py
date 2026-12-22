"""Telling people, where notifications is installed: reviewers when asked to write a review and when a cycle is
due; people when their manager's review is sent, when they get feedback, and when a plan is started for them;
managers when someone sends their self review."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import manager_of


def _tell(place: Any, person: Any, title: str, link: str) -> None:
    with system_context(place) as there:
        notifications.notify(there, [person], "appraisals.review", title, link=link, container=place)


def _name(person: Any) -> str:
    who = identity.actors([person]).get(person)
    return who.display_name if who else ""


@on("appraisals.review.asked")
def asked(ctx: Context, event: Any) -> None:
    if event.kind == "self":
        title = _("Write your self review")
    else:
        title = _("Write a review of %(name)s") % {"name": _name(event.person)}
    _tell(event.container, event.reviewer, title, f"/appraisals/reviews/{event.review}")


@on("appraisals.review.submitted")
def submitted(ctx: Context, event: Any) -> None:
    if event.kind == "manager":
        _tell(event.container, event.person, _("Your manager's review is ready"),
              f"/appraisals/reviews/{event.review}")
    elif event.kind == "self":
        boss = manager_of(event.container, event.person)
        if boss is not None:
            _tell(event.container, boss, _("%(name)s sent their self review") % {"name": _name(event.person)},
                  f"/appraisals/reviews/{event.review}")


@on("appraisals.cycle.due")
def due(ctx: Context, event: Any) -> None:
    _tell(event.container, event.reviewer, _("You have reviews to write before the cycle is due"),
          "/appraisals/reviews")


@on("appraisals.feedback.given")
def given(ctx: Context, event: Any) -> None:
    _tell(event.container, event.to, _("You have new feedback"), "/appraisals/feedback")


@on("appraisals.plan.started")
def plan_started(ctx: Context, event: Any) -> None:
    _tell(event.container, event.person, _("An improvement plan was started for you"),
          f"/appraisals/plans/{event.plan}")


PLUGINS: list[Any] = []
LISTENERS = [asked, submitted, due, given, plan_started]
