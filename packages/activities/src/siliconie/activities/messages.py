"""English texts for activities' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_activity": _("There is no such activity here."),
    "activity_closed": _("It is done or cancelled. Open it again to change it."),
    "activity_is_a_note": _("A note stays as it was kept."),
}

FIELD_MESSAGES = {
    "invalid_activity_kind": _("Choose call, meeting, visit, email, message, task or note."),
    "invalid_activity_direction": _("Only a call, email or message is in or out."),
    "invalid_datetime": _("This is not a date and time."),
    "needs_time_zone": _("Give the time with its time zone, such as 2026-12-22T09:00:00+03:00."),
    "needs_due_at": _("A reminder needs the time it is due."),
    "unknown_subject_type": _("Activities cannot be about that kind of record."),
    "no_such_subject": _("This place keeps no such record."),
    "activity_not_a_member": _("Only members of this place can look after or take part in an activity."),
    "invalid_activity_status": _("Choose open, done or cancelled."),
}
