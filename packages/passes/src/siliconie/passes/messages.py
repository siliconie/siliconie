"""English texts for passes' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_pass": _("There is no such pass here."),
    "no_such_scan": _("There is no such scan here."),
    "pass_revoked": _("That pass was revoked already."),
    "pass_not_revoked": _("That pass is not revoked."),
    "nothing_to_undo": _("That scan let nobody in, or was undone already."),
    "try_again": _("Something went wrong making a code. Try again."),
}

FIELD_MESSAGES = {
    "invalid_pass_status": _("Choose active, used or revoked."),
    "say_who_holds_it": _("Choose a person or give the holder's name."),
    "no_such_person": _("There is no such person."),
    "invalid_uses": _("A pass can be used from 1 to 1,000 times."),
    "ends_before_it_starts": _("It ends before it starts."),
    "too_many_gates": _("A pass opens at most 50 doors."),
}
