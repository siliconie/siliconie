"""English texts for tasks' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_task": _("There is no such task here."),
    "no_such_entry": _("There is no such time entry here."),
    "not_waiting_on": _("That task doesn't wait on the other."),
    "not_yours_to_change": _("You can't change that."),
    "waiting_on_other_tasks": _("It waits on tasks that are not done yet."),
    "subtasks_open": _("Finish or cancel the tasks under it first."),
    "task_has_subtasks": _("It has tasks under it. Remove those first, or cancel it."),
    "task_has_time": _("Time was logged on it. Cancel it instead."),
}

FIELD_MESSAGES = {
    "no_such_scope": _("There is no such thing here to hold tasks."),
    "invalid_priority": _("Choose low, medium, high or urgent."),
    "invalid_task_status": _("Choose todo, doing, review, done or cancelled."),
    "assignee_not_a_member": _("Only members can be given a task."),
    "too_many_assignees": _("A task has at most 10 people."),
    "too_deep": _("Records cannot sit this many levels deep."),
    "task_loop": _("Tasks can't wait on each other in a loop."),
    "invalid_item": _("Give each item as text."),
    "too_many_items": _("A checklist has at most 50 items."),
    "too_many_tags": _("Use at most 10 tags."),
    "due_before_start": _("It is due before it starts."),
    "day_in_future": _("Time can't be logged for days ahead."),
    "out_of_range": _("This number is out of range."),
}
