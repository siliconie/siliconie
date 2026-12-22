"""English texts for contacts' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_contact": _("There is no such contact here."),
    "contact_archived": _("That contact is archived. Bring it back first."),
    "contact_merged": _("This contact was merged into another. Change that one."),
    "contact_same": _("A contact cannot be merged into itself."),
    "contact_kinds_differ": _("A person and an organisation cannot be merged."),
    "contact_person_linked": _("That account is linked to another contact here already."),
}

FIELD_MESSAGES = {
    "invalid_contact_kind": _("Choose person or organisation."),
    "invalid_email": _("This is not an email address."),
    "invalid_phone": _("This is not a phone number."),
    "invalid_tag": _("A tag is up to 40 letters, numbers, spaces, dashes or underscores."),
    "invalid_website": _("Give a web address starting with https://."),
    "only_people_work_for_one": _("Only a person works for an organisation."),
    "no_such_organisation": _("There is no such organisation here."),
    "no_such_person": _("There is no such person."),
    "owner_not_a_member": _("Only a member of this place can look after a contact."),
}
