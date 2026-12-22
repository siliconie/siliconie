"""English texts for goals' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_goal": _("There is no such goal here."),
    "no_such_measure": _("That goal has no such measure."),
    "goals_set_by_managers": _("Here, goals are set by managers."),
    "goal_closed": _("That goal is closed. Reopen it first."),
    "goal_agreed": _("That goal was agreed. Ask your manager to change it."),
    "goal_not_draft": _("Only a draft goal can be proposed."),
    "goal_not_proposed": _("That goal is not waiting to be agreed."),
    "goal_not_active": _("That goal is not under way."),
    "goal_not_closed": _("That goal is not closed."),
    "own_goal": _("Nobody agrees their own goal."),
    "ask_your_manager": _("Ask your manager to close it that way."),
    "goal_has_goals_under_it": _("Other goals serve this one. Move or remove them first."),
    "too_many_measures": _("A goal has at most ten measures."),
    "progress_is_worked_out": _("This goal's progress comes from its measures or the goals under it."),
}

FIELD_MESSAGES = {
    "no_such_parent": _("There is no such goal here or in a place above."),
    "parent_closed": _("That goal was missed or dropped."),
    "parent_loop": _("A goal cannot serve itself or a goal under it."),
    "goal_too_deep": _("Goals go at most six deep."),
    "due_before_start": _("It is due before it starts."),
    "invalid_goal_visibility": _("Choose private or place."),
    "invalid_goal_status": _("Choose done, missed, dropped or active."),
    "invalid_measure_kind": _("Choose number or done."),
    "invalid_confidence": _("Choose on_track, at_risk or off_track."),
    "invalid_measure_number": _("This is not a number."),
    "not_in_your_team": _("You only set goals for the people you manage."),
    "goals_not_a_member": _("Only a member of this place has goals here."),
}
