"""Tasks for the place's staff (``manage``): every task in the place."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, command, query

from . import operations as o

MANAGE = ["manage"]
READ, WRITE = "tasks.read", "tasks.manage"
PERMISSIONS = [READ, WRITE]


@query("tasks.task.list", permission=READ, audiences=MANAGE)
def task_list(ctx: Context, data: o.Listing) -> dict[str, Any]:
    """Tasks here, newest first: in something, by assignee, status, tag, or overdue."""
    return o.listing(ctx, data, staff=True)


@query("tasks.task.board", permission=READ, audiences=MANAGE)
def task_board(ctx: Context, data: o.Board) -> dict[str, Any]:
    """Tasks as columns by status (to do, doing, review, done, cancelled), in their order."""
    return o.board(ctx, data, staff=True)


@query("tasks.task.show", permission=READ, audiences=MANAGE)
def task_show(ctx: Context, data: o.One) -> dict[str, Any]:
    """A task with its checklist, subtasks, the tasks it waits on and the time spent."""
    return o.show(ctx, data, staff=True)


@command("tasks.task.create", permission=WRITE, audiences=MANAGE)
def task_create(ctx: Context, data: o.Create) -> dict[str, Any]:
    """Add a task, perhaps in something or under another task. The people given it are told."""
    return o.create(ctx, data, staff=True)


@command("tasks.task.update", permission=WRITE, audiences=MANAGE)
def task_update(ctx: Context, data: o.Update) -> dict[str, Any]:
    """Change a task or move it along. It can't be done while tasks it waits on or tasks under it are open."""
    return o.update(ctx, data, staff=True)


@command("tasks.task.remove", permission=WRITE, audiences=MANAGE)
def task_remove(ctx: Context, data: o.One) -> dict[str, Any]:
    """Remove a task with no subtasks and no time logged. Otherwise cancel it."""
    return o.remove(ctx, data, staff=True)


@command("tasks.task.link", permission=WRITE, audiences=MANAGE)
def task_link(ctx: Context, data: o.Needs) -> dict[str, Any]:
    """Say a task waits on another: it can't be done first."""
    return o.link(ctx, data, staff=True)


@command("tasks.task.unlink", permission=WRITE, audiences=MANAGE)
def task_unlink(ctx: Context, data: o.Needs) -> dict[str, Any]:
    """A task no longer waits on another."""
    return o.unlink(ctx, data, staff=True)


@command("tasks.time.log", permission=WRITE, audiences=MANAGE)
def time_log(ctx: Context, data: o.Log) -> dict[str, Any]:
    """Log time spent on a task, for yourself or someone else."""
    return o.log(ctx, data, staff=True)


@command("tasks.time.remove", permission=WRITE, audiences=MANAGE)
def time_remove(ctx: Context, data: o.One) -> dict[str, Any]:
    """Take back time logged by mistake."""
    return o.unlog(ctx, data, staff=True)


OPERATIONS = [task_list, task_board, task_show, task_create, task_update, task_remove, task_link, task_unlink,
              time_log, time_remove]
