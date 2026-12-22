"""English texts for training's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_course": _("There is no such course here."),
    "course_retired": _("That course is retired."),
    "no_such_session": _("There is no such session of this course."),
    "session_finished": _("That session was held or cancelled."),
    "session_full": _("That session is full."),
    "no_such_enrolment": _("There is no such enrolment here."),
    "course_closed_to_requests": _("This course takes enrolments from HR only."),
    "already_in_course": _("You are enrolled in this course already, or have asked to be."),
    "decide_your_own": _("Someone else decides your own request."),
    "not_requested": _("That enrolment is not waiting for a decision."),
    "enrolment_finished": _("That enrolment is finished."),
    "not_in_course": _("Only someone enrolled can complete it."),
    "not_finished": _("Rate a course once you have finished it."),
}

FIELD_MESSAGES = {
    "invalid_course_mode": _("Choose in_person, online, self_paced or blended."),
    "invalid_course_hours": _("Give hours of zero or more."),
    "invalid_pay": _("Give an amount of zero or more, with at most two decimals."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_pass_mark": _("A pass mark is from 0 to 100."),
    "invalid_score": _("A score is from 0 to 100."),
    "invalid_course_skills": _("Give at most 20 skills, each with a level from 1 to 4."),
    "no_such_skill": _("There is no such skill here."),
    "invalid_certificate": _("A certificate has a title, maybe a kind, and lasts 1 to 240 months."),
    "ends_before_it_starts": _("It ends before it starts."),
    "invalid_seats": _("Give 1 to 10000 seats, or none."),
    "invalid_session_status": _("Choose held or cancelled."),
    "invalid_people": _("Name 1 to 200 people."),
    "due_in_the_past": _("The due day has passed. Set a new one."),
    "training_not_a_member": _("Only a member of this place can be trained here."),
    "invalid_rating": _("Give a rating from 1 to 5."),
}
