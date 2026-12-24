# siliconie-tasks

Tasks about anything a place does: on their own, or within something another package keeps (a project, a case, an
event), and in a section of it (a milestone).

- **A task** has a title, a description, a priority (`low`, `medium`, `high`, `urgent`), up to 10 people doing it,
  start and due dates, a checklist of up to 50 items (each keeps its id), up to 10 tags and an estimate in hours.
- **Moving along:** `todo`, `doing`, `review`, `done`, `cancelled`. A task can't be done while a task it waits on is
  open, or while tasks under it are. Each status has its own order, for a board (`tasks.task.board`).
- **Subtasks** sit up to three levels deep and join their parent's scope. **Dependencies** say a task waits on
  another; loops are refused.
- **Time:** people log minutes spent on a day (not days ahead), billable or not, with a note. A task with time
  logged can't be removed, only cancelled, so the record of work stays.
- **Who sees what.** The place's staff (`manage`) see and change every task. The people doing a task see it, move it
  along, tick its checklist and log time on it, but don't change what it is. A package whose things hold tasks plugs
  in a `tasks.scope` (see `siliconie.tasks.application.ports.Scope`): it says which place keeps a thing, who may
  see or change its tasks, and who may be given them. `projects` does for projects.
- **Telling people** (with `notifications`): people given a task, its creator when it's done, and the people doing
  it the day before it is due.
- **Personal data.** An export lists the tasks given to someone and the time they logged. Erasing them clears the
  notes on their time; tasks and hours stay as the place's record.

## Errors

`no_such_task`, `no_such_entry`, `not_waiting_on`, `not_yours_to_change`, `waiting_on_other_tasks`, `subtasks_open`,
`task_has_subtasks`, `task_has_time`; fields: `no_such_scope`, `invalid_priority`, `invalid_task_status`,
`assignee_not_a_member`, `too_many_assignees`, `too_deep`, `task_loop`, `invalid_item`, `too_many_items`,
`too_many_tags`, `due_before_start`, `day_in_future`, `out_of_range`.
