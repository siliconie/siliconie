"""English texts for enrolment's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_student": _("There is no such student here."),
    "no_such_guardian": _("There is no such guardian here."),
    "no_such_enrolment": _("There is no such enrolment here."),
    "no_such_placement": _("There is no such place in a class here."),
    "too_many_guardians": _("A student has at most six guardians."),
    "student_inactive": _("That student has left."),
    "already_in_programme": _("That student is already enrolled in this programme."),
    "enrolment_cannot_move": _("That enrolment cannot go that way now."),
    "class_full": _("That class is full."),
}

FIELD_MESSAGES = {
    "student_born_in_future": _("That day has not come yet."),
    "invalid_student_sex": _("Choose female or male, or leave it out."),
    "invalid_student_number": _("Use up to 30 letters, digits, dots, dashes or slashes."),
    "student_number_taken": _("Another student here has that number."),
    "guardian_needs_a_way_to_reach": _("Give a phone, an email or their account."),
    "no_such_programme_here": _("There is no such programme here."),
    "no_such_period_here": _("There is no such year or term here."),
    "no_such_class_here": _("There is no such class here."),
    "invalid_enrolment_action": _("Choose suspend, resume, withdraw, graduate or transfer."),
    "class_inactive": _("That class is inactive."),
    "not_enrolled_in_programme": _("That student is not enrolled in this class's programme."),
    "class_of_another_stage": _("That class is of another stage."),
    "not_the_next_stage": _("That class is not of the next stage of the same programme."),
    "same_year_or_term": _("That class is in the same year or term."),
}
