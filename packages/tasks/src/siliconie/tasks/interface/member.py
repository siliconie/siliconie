"""Tasks for everyone else (``member``): the tasks you do, and the tasks in things you belong to (a project) where
that package lets you in. People doing a task move it along, tick its checklist and log time on it."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, command, query

from . import operations as o

MEMBER = ["member"]
WORK = "tasks.work"
PERMISSIONS = [WORK]


@query("tasks.mine.list", permission=WORK, audiences=MEMBER)
def mine_list(ctx: Context, data: o.Listing) -> dict[str, Any]:
    """Tasks given to you here, newest first; "open" for those still to do."""
    return o.listing(ctx, data, staff=False, mine=True)


@query("tasks.work.list", permission=WORK, audiences=MEMBER)
def work_list(ctx: Context, data: o.Listing) -> dict[str, Any]:
    """Tasks in something you belong to (a project)."""
    return o.listing(ctx, data, staff=False)


@query("tasks.work.board", permission=WORK, audiences=MEMBER)
def work_board(ctx: Context, data: o.Board) -> dict[str, Any]:
    """The board of something you belong to."""
    return o.board(ctx, data, staff=False)


@query("tasks.work.show", permission=WORK, audiences=MEMBER)
def work_show(ctx: Context, data: o.One) -> dict[str, Any]:
    """A task you do or can see."""
    return o.show(ctx, data, staff=False)


@command("tasks.work.create", permission=WORK, audiences=MEMBER)
def work_create(ctx: Context, data: o.Create) -> dict[str, Any]:
    """Add a task in something you may change (a project you work on)."""
    return o.create(ctx, data, staff=False)


@command("tasks.work.update", permission=WORK, audiences=MEMBER)
def work_update(ctx: Context, data: o.Update) -> dict[str, Any]:
    """Move a task along or tick its checklist; change more where you may change what it is in."""
    return o.update(ctx, data, staff=False)


@command("tasks.work.remove", permission=WORK, audiences=MEMBER)
def work_remove(ctx: Context, data: o.One) -> dict[str, Any]:
    """Remove a task in something you may change."""
    return o.remove(ctx, data, staff=False)


@command("tasks.work.link", permission=WORK, audiences=MEMBER)
def work_link(ctx: Context, data: o.Needs) -> dict[str, Any]:
    """Say a task waits on another."""
    return o.link(ctx, data, staff=False)


@command("tasks.work.unlink", permission=WORK, audiences=MEMBER)
def work_unlink(ctx: Context, data: o.Needs) -> dict[str, Any]:
    """A task no longer waits on another."""
    return o.unlink(ctx, data, staff=False)


@command("tasks.work.log", permission=WORK, audiences=MEMBER)
def work_log(ctx: Context, data: o.Log) -> dict[str, Any]:
    """Log time you spent on a task."""
    data.person = None
    return o.log(ctx, data, staff=False)


@command("tasks.work.unlog", permission=WORK, audiences=MEMBER)
def work_unlog(ctx: Context, data: o.One) -> dict[str, Any]:
    """Take back time you logged by mistake."""
    return o.unlog(ctx, data, staff=False)


OPERATIONS = [mine_list, work_list, work_board, work_show, work_create, work_update, work_remove, work_link,
              work_unlink, work_log, work_unlog]
