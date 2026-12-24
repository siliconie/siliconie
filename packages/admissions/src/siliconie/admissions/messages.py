"""English texts for admissions' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_intake": _("There is no such intake here."),
    "no_such_admission_application": _("There is no such application here."),
    "intake_closed": _("That intake is closed."),
    "intake_has_applications": _("That intake has applications. Close it instead."),
    "intake_not_taking": _("That intake is not taking applications now."),
    "intake_full": _("Every place in that intake is offered or taken."),
    "too_many_applications": _("You sent as many applications to this intake as one person may."),
    "already_applying": _("An application for this person to this intake is already going."),
    "application_decided": _("That application is decided, so it can no longer be changed."),
    "place_offer_expired": _("That offer ran out."),
    "cannot_review_now": _("Only an application not yet decided is reviewed."),
    "cannot_waitlist_now": _("Only an application not yet decided goes on the waiting list."),
    "cannot_offer_now": _("Only an application not yet decided is offered a place."),
    "cannot_reject_now": _("That application can no longer be turned down."),
    "cannot_accept_now": _("Only an offered place is taken up."),
    "cannot_decline_now": _("Only an offered place is turned down."),
    "cannot_admit_now": _("Only someone who took up their place is admitted."),
    "cannot_withdraw_now": _("That application is already settled."),
}

FIELD_MESSAGES = {
    "no_such_programme_here": _("There is no such programme here."),
    "no_such_period_here": _("There is no such year or term here."),
    "intake_period_closed": _("That year or term is closed."),
    "intake_closes_before_opening": _("It closes before it opens."),
    "seats_below_offers": _("More places than that are already offered or taken."),
    "offer_expires_in_past": _("That day has passed."),
    "invalid_application_status": _("There is no such status."),
    "born_in_future": _("That day has not come yet."),
    "invalid_sex": _("Choose female or male, or leave it out."),
    "give_a_way_to_reach": _("Give an email or a phone number to be reached on."),
}
