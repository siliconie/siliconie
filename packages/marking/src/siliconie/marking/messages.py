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
    "script_has_no_candidate": _("Settle whose script it is first."),
    "script_has_no_pages": _("Add the pages of the script first."),
    "scheme_not_readable": _("No marking scheme could be read there: give clear pictures, a Word document or its "
                             "text, or type it in."),
    "scheme_pdf_not_readable": _("No text could be read in that PDF: give a Word or Excel file, or pictures of it."),
    "nothing_proposed": _("No marks are proposed for that script."),
    "gradebook_wont_take_marks": _("The gradebook won't take these marks: you must teach that subject in that class, "
                                   "and its marks mustn't be published yet."),
}

FIELD_MESSAGES = {
    "invalid_exam_questions": _("Give each question its own number and most marks above nothing, at most 100."),
    "invalid_candidates": _("Give each candidate an exam number, at most 2000 candidates."),
    "candidate_number_taken": _("That exam number is listed already."),
    "invalid_script_mark": _("Give a mark of at least nothing."),
    "scheme_file_not_known": _("Give the scheme as a PDF, Word, Excel, CSV or text file, or type it in."),
    "no_such_marker": _("There's nothing by that name to mark answers here."),
    "too_many_script_pages": _("A script has at most 20 pages."),
    "mark_every_question": _("Give a mark for every question, 0 where there is no answer."),
    "no_such_reader": _("There's no such reader here."),
    "no_such_candidate_number": _("No candidate without a script has that exam number."),
    "no_such_exam_question": _("That isn't one of the exam's questions."),
    "more_than_the_question": _("That's more than the question's most marks."),
    "script_not_readable": _("That scan couldn't be read: give a clear JPEG or PNG picture under 5 MB, or type the "
                             "marks instead."),
    "no_such_marks_destination": _("There's no such place to send marks to here."),
    "invalid_candidate_match": _("Match by reg_number or exam_number."),
}
