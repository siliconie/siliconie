"""English texts for quizzes' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_quiz": _("There is no such quiz here."),
    "no_such_attempt": _("There is no such attempt."),
    "quiz_not_open": _("That quiz is not open now."),
    "no_tries_left": _("You have used all your tries at that quiz."),
    "quiz_has_no_questions": _("That quiz has no questions yet."),
    "quiz_has_attempts": _("People have taken that quiz, so its questions can no longer change."),
    "attempt_submitted": _("That attempt is already handed in."),
    "attempt_not_submitted": _("That attempt is not handed in yet."),
}

FIELD_MESSAGES = {
    "invalid_quiz_mode": _("Choose practice, exam or survey."),
    "invalid_feedback": _("Choose after each answer, after handing in, or never."),
    "too_many_quiz_questions": _("Give up to 200 questions."),
    "no_such_pool_here": _("There is no such question pool here."),
    "questions_or_pool": _("Choose questions or a pool, not both."),
    "closes_before_opening": _("A quiz must close after it opens."),
    "not_in_this_attempt": _("That question is not in this attempt."),
}
