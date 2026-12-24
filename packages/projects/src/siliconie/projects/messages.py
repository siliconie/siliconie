"""English texts for projects' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_project": _("There is no such project here."),
    "no_such_member": _("That person is not on the team."),
    "no_such_milestone": _("There is no such milestone here."),
    "no_such_risk": _("There is no such risk or issue here."),
    "no_such_cost": _("There is no such cost here."),
    "not_a_lead": _("Only the project's leads can do that."),
    "only_viewing": _("You can follow this project but not change it."),
    "project_closed": _("That project is closed. Reopen it first."),
    "last_lead": _("A project keeps at least one lead."),
}

FIELD_MESSAGES = {
    "invalid_severity": _("Choose low, medium or high."),
    "invalid_project_status": _("Choose planning, active, on_hold, completed or cancelled."),
    "invalid_role": _("Choose lead, member or viewer."),
    "invalid_milestone_status": _("Choose open, reached or missed."),
    "invalid_risk_kind": _("Choose risk or issue."),
    "invalid_risk_status": _("Choose open, handling or resolved."),
    "not_a_member_here": _("Only members of this place can join the team."),
    "team_full": _("A project team has at most 200 people."),
    "too_many_project_milestones": _("A project has at most 50 milestones."),
    "not_on_the_team": _("Choose someone on the team."),
    "ends_before_it_starts": _("It ends before it starts."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "out_of_range": _("This number is out of range."),
}
