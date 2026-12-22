"""English texts for appraisals' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_cycle": _("There is no such review cycle here."),
    "no_such_review": _("There is no such review here."),
    "no_such_plan": _("There is no such improvement plan here."),
    "cycle_opened": _("That cycle was opened already."),
    "cycle_not_open": _("That cycle is not open."),
    "nobody_to_review": _("There is nobody to review. Name people, or add staff."),
    "review_sent": _("That review was sent already."),
    "review_not_sent": _("That review has not been sent yet."),
    "not_your_review": _("Someone else writes that review."),
    "no_peer_reviews": _("This cycle has no peer reviews."),
    "too_many_peers": _("At most five peers review each person."),
    "already_acknowledged": _("You said so already."),
    "plan_open": _("They have an improvement plan open already."),
    "plan_closed": _("That plan is closed."),
}

FIELD_MESSAGES = {
    "appraisals_not_a_member": _("Only a member of this place can be in its appraisals."),
    "ends_before_it_starts": _("It ends before it starts."),
    "due_in_the_past": _("The due day has passed. Set a new one."),
    "invalid_review_kinds": _("Choose from self, manager and peer."),
    "invalid_questions": _("Give 1 to 30 questions, each with a key, a text and a kind (rating or text)."),
    "invalid_scale": _("Choose a scale of 3, 4, 5 or 10."),
    "invalid_answers": _("Answer only this cycle's questions."),
    "rating_out_of_scale": _("A rating is a whole number on the cycle's scale."),
    "ratings_missing": _("Answer every rating before sending."),
    "reviews_themselves": _("Nobody reviews themselves here."),
    "not_in_cycle": _("They are not in this cycle."),
    "feedback_to_yourself": _("Give feedback to someone else."),
    "invalid_feedback_kind": _("Choose praise or suggestion."),
    "invalid_items": _("Give at most 20 things to do."),
    "invalid_plan_outcome": _("Choose passed, extended, failed or cancelled."),
    "not_in_your_team": _("You only do this for the people you manage."),
}
