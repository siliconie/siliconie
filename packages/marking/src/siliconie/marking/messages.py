"""English texts for marking's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_exam": _("There is no such exam of yours."),
    "no_such_exam_candidate": _("There is no such candidate."),
    "no_such_script": _("There is no such script."),
    "exam_has_scripts": _("The exam has scripts; its questions can't change number now."),
    "candidate_has_a_script": _("That candidate has a script; remove the script first."),
    "script_is_final": _("That script's marks are final."),
    "script_needs_review": _("Settle everything in review before making the marks final."),
}

FIELD_MESSAGES = {
    "invalid_exam_questions": _("Give each question its own number and most marks above nothing, at most 100."),
    "invalid_candidates": _("Give each candidate an exam number, at most 2000 candidates."),
    "candidate_number_taken": _("That exam number is listed already."),
    "invalid_script_mark": _("Give a mark of at least nothing."),
    "no_such_reader": _("There's no such reader here."),
    "no_such_candidate_number": _("No candidate without a script has that exam number."),
    "no_such_exam_question": _("That isn't one of the exam's questions."),
    "more_than_the_question": _("That's more than the question's most marks."),
}
