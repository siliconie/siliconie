"""English texts for academics' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_period": _("There is no such year or term here."),
    "no_such_programme": _("There is no such programme here."),
    "no_such_academic_subject": _("There is no such subject here."),
    "no_such_curriculum_entry": _("That subject is not in this curriculum."),
    "no_such_class": _("There is no such class here."),
    "no_such_teaching": _("That class does not take such a subject."),
    "period_closed": _("That year or term is closed. Reopen it first."),
    "period_not_open": _("Only an open year or term can be closed."),
    "year_not_open": _("Open the year before its terms."),
    "terms_still_open": _("Close this year's terms first."),
    "period_in_use": _("That year or term has terms, classes or records. Close it instead."),
    "programme_in_use": _("That programme has classes. Make it inactive instead."),
    "subject_in_use": _("That subject is taught or in a curriculum. Make it inactive instead."),
    "class_in_use": _("That class has students or records. Make it inactive instead."),
    "too_many_subjects": _("A stage or a class takes at most forty subjects."),
    "not_your_class": _("You neither lead nor teach in that class."),
}

FIELD_MESSAGES = {
    "class_period_closed": _("That year or term is closed."),
    "invalid_period_kind": _("Choose year or term."),
    "invalid_period_status": _("Choose open or closed."),
    "no_such_year": _("There is no such year here."),
    "term_outside_year": _("A term lies inside its year."),
    "year_leaves_out_terms": _("The year would leave some of its terms outside it."),
    "periods_overlap": _("This overlaps another year, or another term of the same year."),
    "period_name_taken": _("Another year or term here has that name."),
    "period_ends_before_start": _("It ends before it starts."),
    "term_too_long": _("A year or term lasts at most about two years."),
    "invalid_academic_code": _("Use up to 20 capital letters, digits, dots, dashes or slashes."),
    "academic_code_taken": _("Another one here has that code."),
    "stages_in_use": _("Some classes or curriculum subjects are in the stages you would drop."),
    "subject_inactive": _("That subject is inactive."),
    "own_prerequisite": _("A subject is not its own prerequisite."),
    "programme_inactive": _("That programme is inactive."),
    "class_name_taken": _("Another class in that year or term has that name."),
    "teacher_not_a_member": _("Only a member of this place teaches here."),
    "class_takes_subject": _("That class already takes this subject."),
    "subject_not_in_curriculum": _("That subject is not in this stage's curriculum."),
}
