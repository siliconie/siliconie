"""English texts for incidents' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_incident": _("There is no such incident here."),
    "no_such_incident_action": _("That incident has no such action."),
    "not_your_place": _("Only members of this place report incidents here."),
    "incident_closed": _("That incident is closed."),
    "incident_action_done": _("That action is done already."),
    "incident_actions_open": _("Finish the incident's actions before closing it."),
    "incident_not_investigated": _("Record the findings and root cause before closing it."),
    "incident_not_reported": _("This one must be reported to the authorities; record when it was first."),
}

FIELD_MESSAGES = {
    "invalid_incident_kind": _("Choose injury, near_miss, property_damage, environmental, dangerous_occurrence, "
                               "security, ill_health or other."),
    "invalid_incident_severity": _("Choose minor, moderate, serious, major or fatal."),
    "invalid_root_cause": _("Choose people, equipment, process, environment, materials, management or other."),
    "invalid_person_involved": _("Each person needs a name, a role (injured, involved, witness), a treatment and "
                                 "the days lost."),
    "invalid_photos": _("Give at most 20 photos, as file ids."),
    "happened_in_the_future": _("That time hasn't come yet."),
    "invalid_hours_worked": _("Give the hours worked as a number above 0."),
    "too_many_actions": _("An incident takes at most 50 actions."),
    "invalid_about": _("Say the kind and id of what this is about."),
    "due_before_today": _("Choose a due day from today on."),
    "day_in_the_future": _("A day that hasn't come yet can't be logged."),
    "invalid_period": _("Choose an end after the start, not too far apart."),
    "not_in_this_place": _("They aren't a member of this place."),
}
