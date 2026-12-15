"""English texts for documents' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "document_not_found": _("There is no such document here."),
    "document_kind_unknown": _("That kind of document is not known here."),
    "document_void": _("This document was voided."),
}

FIELD_MESSAGES = {
    "document_file_unknown": _("Upload the file for this document first."),
    "invalid_prefix": _("Use 1 to 8 capital letters or digits."),
}
