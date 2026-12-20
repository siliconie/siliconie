"""English texts for forks' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_original": _("There is no such repository to copy."),
    "no_such_fork": _("This is not a copy of another repository."),
    "no_such_sent": _("There is nothing like that sent."),
    "forks_original_gone": _("The original is no longer there, or no longer offered. Your copy stays as it is."),
    "forks_nothing_to_copy": _("There is nothing in it yet."),
    "forks_erased": _("The text of one of its items was erased. It needs a text again before it can be copied."),
    "forks_too_many_files": _("It has too many files to copy at once."),
    "forks_no_returns": _("The original does not take changes from copies."),
    "forks_nothing_to_send": _("Your copy has no changes of its own to send."),
}

FIELD_MESSAGES = {
    "forks_licence_forbids_changes": _("This licence does not let others build on it. Choose another to offer it."),
    "forks_licence_must_stay": _("Work you built on asks to keep its licence."),
    "forks_licence_no_trade": _("Work you built on may not be used to make money, so this cannot allow it."),
    "forks_not_on_main": _("Choose a revision of its main branch."),
}
