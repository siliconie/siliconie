"""English texts for templates' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "unknown_template": _("There is no such template."),
    "kind_cannot_capture": _("Templates of this kind can't be started from something you have."),
    "template_empty": _("Give the template some content first."),
    "nothing_new": _("Nothing changed since the last version."),
    "template_not_published": _("This template isn't published."),
    "template_was_published": _("This template was published. Withdraw it instead."),
    "template_not_hidden": _("This template isn't hidden."),
    "may_not_make_this_kind": _("You may not make this kind of thing in this place."),
}

FIELD_MESSAGES = {
    "unknown_template_kind": _("Nothing here can be made from templates of this kind."),
    "invalid_template_visibility": _("Choose place or everyone."),
    "invalid_template_status": _("Choose draft, published or withdrawn."),
    "payload_not_an_object": _("Give the content as an object of named values."),
    "payload_too_large": _("The content is too large for a template."),
    "too_many_tags": _("Use at most 10 tags."),
    "no_such_version": _("There is no such version."),
}
