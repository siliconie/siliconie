"""English texts for links' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_thing": _("There is nothing like that to link, or you may not see it."),
    "no_such_link": _("There is no such link."),
    "links_to_itself": _("A thing cannot be linked to itself."),
    "links_already": _("These two are already linked this way."),
    "links_too_many": _("This has as many links as it may have. Remove some first."),
    "links_too_many_waiting": _("Many suggestions already wait here. Try again once some are decided."),
    "links_circle": _("This link would lead back to where it starts."),
    "links_not_suggested": _("This link is not waiting for a decision."),
    "links_may_not_decide": _("Only someone who may change what it links from can decide this."),
    "links_may_not_remove": _("Only someone who may change what it links from can remove this link."),
}

FIELD_MESSAGES = {
    "links_bad_type": _("Name a kind of thing, such as versions.item."),
    "links_bad_id": _("Give the thing's id."),
    "links_type_unknown": _("Things of this kind cannot be linked."),
    "links_kind_unknown": _("There is no such kind of link."),
    "links_kind_not_from": _("This kind of link cannot start from this kind of thing."),
    "links_kind_not_to": _("This kind of link cannot lead to this kind of thing."),
    "links_kind_same_type": _("This kind of link joins only things of the same kind."),
    "links_bad_status": _("Choose confirmed, suggested or rejected."),
    "links_too_deep": _("Choose from 1 to 3 steps."),
}
