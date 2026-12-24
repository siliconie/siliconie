"""English texts for questions' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_question": _("There is no such question here."),
    "no_such_pool": _("There is no such question pool here."),
    "question_in_use": _("That question is in use. Archive it instead."),
    "pool_in_use": _("That pool is in use."),
}

FIELD_MESSAGES = {
    "invalid_question_kind": _("Choose single, multiple, true or false, short, number, order, match or written."),
    "invalid_options": _("Give from 2 to 12 options, each with a label; matches need left and right sides."),
    "answer_not_an_option": _("The right answer must be one of the options."),
    "answer_true_or_false": _("Say whether the answer is true or false."),
    "accept_some_answers": _("Give from 1 to 20 accepted answers."),
    "order_every_option": _("The right order must use every option once."),
    "match_every_left": _("Give each left item its right match, with at least two pairs."),
    "difficulty_one_to_five": _("Choose a difficulty from 1 (easy) to 5 (hard)."),
    "difficulty_range": _("The highest difficulty cannot be below the lowest."),
    "too_many_question_tags": _("Give up to 10 tags."),
    "no_such_question_here": _("Some of those questions are not here."),
    "pool_needs_questions_or_tags": _("Choose questions, or tags, kinds or difficulties to draw from."),
}
