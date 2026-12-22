"""English texts for skills' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_holding": _("That skill is not held here."),
    "no_such_need": _("There is no such need here."),
}

FIELD_MESSAGES = {
    "no_such_skill": _("There is no such skill here."),
    "skill_archived": _("That skill is archived."),
    "skill_exists": _("There is a skill with that name here already."),
    "invalid_level": _("Choose a level from 1 (beginner) to 4 (expert)."),
    "holder_not_a_member": _("Only a member of this place can hold its skills."),
    "unknown_target_type": _("Nothing installed needs skills of that type."),
    "no_such_target": _("There is no such record here."),
    "invalid_date": _("This is not a date."),
}
