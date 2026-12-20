"""English texts for merging's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "merging_nothing_new": _("There is nothing new to bring in."),
    "merging_unrelated": _("These branches have nothing in common."),
    "merging_moved_on": _("Somebody saved to one of the branches since you opened this. Look again before merging."),
    "merging_unsettled": _("Both branches changed the same things. Settle each of them first."),
}

FIELD_MESSAGES = {
    "merging_same_branch": _("Choose two different branches."),
    "merging_not_changed": _("Choose items this branch changed."),
    "merging_settled_wrong": _("This cannot be settled that way."),
}
