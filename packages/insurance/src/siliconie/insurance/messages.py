"""English texts for insurance's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_scheme": _("There is no such insurance scheme here."),
    "no_such_cover": _("There is no such cover for that patient here."),
    "no_such_insurance_claim": _("There is no such insurance claim here."),
    "no_such_visit": _("There is no such visit here."),
    "no_such_patient": _("There is no such patient here."),
    "scheme_not_taken": _("This place no longer takes that scheme."),
    "member_number_taken": _("That member number is on another patient's cover."),
    "visit_cancelled": _("That visit was cancelled."),
    "not_covered_that_day": _("That cover wasn't valid on the day of the visit."),
    "visit_claimed_already": _("That visit is already claimed on that cover."),
    "visit_billed": _("That visit is billed already."),
    "claim_submitted": _("That claim is submitted; what it claims doesn't change."),
    "claim_not_submitted": _("Submit the claim first."),
    "claim_decided": _("This claim was decided already."),
    "claim_not_approved": _("Only an approved claim can be paid."),
    "claim_paid": _("That claim is paid."),
}

FIELD_MESSAGES = {
    "invalid_copay": _("Give a co-payment from 0 to 100 percent."),
    "invalid_scheme_kind": _("Choose public, private, employer or community."),
    "ends_before_it_starts": _("It ends before it starts."),
    "invalid_claim_item": _("Each item needs a description, a quantity and an amount above zero."),
    "more_than_claimed": _("The scheme can't approve more than was claimed."),
    "say_why_it_was_cut": _("Say why the scheme cut or rejected the claim."),
    "invalid_claim_status": _("Choose draft, submitted, approved, partly_approved, rejected or paid."),
}
