"""English texts for assays' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_assay": _("There is no such assay."),
    "assay_withdrawn": _("That assay was withdrawn."),
    "not_your_own_assay_to_check": _("Someone else has to check an assay you recorded."),
}

FIELD_MESSAGES = {
    "no_such_assay_subject": _("There's no such thing here to assay."),
    "invalid_assay_source": _("Choose declared or lab."),
    "lab_needs_a_report": _("A lab's result needs the lab's name and its report attached."),
    "reported_before_sampled": _("A report can't come before its sample was taken."),
    "invalid_assay_results": _("Give each result a name and a value of at least nothing, each name once."),
}
