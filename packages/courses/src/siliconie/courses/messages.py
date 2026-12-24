"""English texts for courses' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_course": _("There is no such course here."),
    "no_such_unit": _("There is no such unit here."),
    "no_such_lesson": _("There is no such lesson here."),
    "course_has_no_lessons": _("Add a lesson before publishing the course."),
    "course_has_learners": _("People are taking that course. Archive it instead."),
    "unit_has_lessons": _("Move or remove that unit's lessons first."),
    "course_closed_to_enrol": _("That course is not taking new learners."),
    "no_such_course_enrolment": _("You are not enrolled in that course."),
    "lesson_locked": _("Finish the lessons before this one first."),
    "pass_the_quiz_first": _("Pass this lesson's quiz to finish it."),
}

FIELD_MESSAGES = {
    "invalid_lesson_kind": _("Choose text, video or quiz."),
    "quizzes_not_installed": _("Quizzes are not available here."),
    "no_such_quiz_here": _("There is no such quiz here."),
}
