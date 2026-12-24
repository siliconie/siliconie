"""English texts for gradebook's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_scale": _("There is no such grading scale here."),
    "no_such_assessment": _("There is no such assessment here."),
    "no_such_gradebook_student": _("There is no such student in that class."),
    "not_your_subject": _("You do not teach that subject to that class."),
    "assessment_published": _("That assessment's marks are out. Ask the office to change them."),
    "assessment_marked": _("That assessment has marks. Clear them first."),
}

FIELD_MESSAGES = {
    "no_such_gradebook_class": _("There is no such class here."),
    "class_does_not_take_subject": _("That class does not take this subject."),
    "invalid_assessment_kind": _("Choose test, exam, assignment, project, practical or other."),
    "marks_above_out_of": _("Some marks are above that."),
    "not_in_gradebook_class": _("Someone named does not sit in this class."),
    "invalid_grading_scale": _("Give from 2 to 20 grades, each with a starting percentage and a grade."),
    "scale_out_of_order": _("List grades from the top, each starting lower than the one above."),
    "scale_must_reach_zero": _("The lowest grade starts at 0."),
}
