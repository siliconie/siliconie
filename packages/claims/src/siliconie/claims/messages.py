"""English texts for claims' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "claims_subject_unknown": _("Nothing of that kind can be claimed for."),
    "claim_not_allowed": _("You cannot claim for this."),
    "claim_not_found": _("There is no such claim here."),
    "claim_open_already": _("You have an open claim for this already."),
    "claim_decided": _("This claim was decided already."),
}

FIELD_MESSAGES = {
    "invalid_claim_kind": _("Use lost, damaged, late or other."),
    "claim_file_unknown": _("Upload the evidence for this claim first."),
    "over_claimed": _("Approve at most what was claimed."),
}
