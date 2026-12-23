"""English texts for verification's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_verification": _("There is no such claim."),
    "no_such_place": _("There is no such place."),
    "verification_already_open": _("A claim of this kind is already waiting. Add to it or withdraw it first."),
    "verification_submitted": _("That claim is waiting to be decided."),
    "verification_under_review": _("Staff are deciding that claim now."),
    "verification_verified": _("That claim is verified."),
    "verification_rejected": _("That claim was not verified. Send it again with new evidence."),
    "verification_revoked": _("That verification was withdrawn."),
    "verification_withdrawn": _("That claim was withdrawn."),
    "own_verification": _("Nobody decides a claim they made or that is about them."),
    "invalid_verification_status": _("Choose open or a claim status."),
}

FIELD_MESSAGES = {
    "invalid_verification_kind": _("Choose a kind of claim."),
    "invalid_verification_details": _("Give up to 30 short facts, each a name and a value."),
    "invalid_verification_status": _("Choose open or a claim status."),
    "invalid_check": _("Each check needs what was checked, and passed, failed or not applicable."),
    "too_many_checks": _("Record at most 30 checks."),
    "checks_needed": _("Record what you checked."),
    "a_check_failed": _("A check failed, so it cannot be verified. Reject it instead."),
    "invalid_verification_method": _("Choose how it was checked."),
    "reason_needed": _("Say why, in a few words."),
    "date_passed": _("That date has passed."),
    "invalid_date": _("This is not a date."),
    "too_much_evidence": _("A claim has at most 20 evidence files."),
    "evidence_file_unknown": _("Upload the file for this claim first."),
}
