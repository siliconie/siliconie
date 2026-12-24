"""English texts for registers' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_register": _("There is no such register here."),
    "no_such_register_class": _("There is no such class here."),
    "no_such_register_student": _("There is no such student here."),
    "not_your_register": _("You neither lead nor teach that class or lesson."),
    "register_too_old": _("That day's register can no longer be changed by a teacher. Ask the office."),
    "nothing_to_excuse": _("That student was not absent or late."),
}

FIELD_MESSAGES = {
    "register_day_ahead": _("That day has not come yet."),
    "register_day_outside_period": _("That day is outside the class's year or term."),
    "class_has_no_such_subject": _("That class does not take this subject."),
    "not_in_this_class": _("Someone named does not sit in this class."),
    "not_in_this_register": _("That student is not in this register."),
    "invalid_mark": _("Choose present, absent, late or excused."),
    "invalid_minutes_late": _("Minutes late go only with late, from 1 to 600."),
    "invalid_register_range": _("Choose up to about a year, ending after it starts."),
}
