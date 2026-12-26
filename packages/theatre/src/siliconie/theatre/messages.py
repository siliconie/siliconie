"""English texts for theatre's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_theatre": _("There is no such theatre here."),
    "no_such_operation": _("There is no such operation here."),
    "no_such_visit": _("There is no such visit here."),
    "no_such_patient": _("There is no such patient here."),
    "visit_cancelled": _("That visit was cancelled."),
    "theatre_closed": _("That theatre is closed."),
    "theatre_booked_then": _("That theatre has another operation then."),
    "operation_under_way": _("That operation is under way."),
    "operation_done": _("That operation is finished or cancelled."),
    "not_booked": _("That operation isn't waiting to be signed in."),
    "not_signed_in": _("Sign the patient in before the time out."),
    "not_in_theatre": _("That operation hasn't started."),
    "operation_not_finished": _("That operation isn't finished."),
    "safety_check_failed": _("A safety check isn't done: put it right before going on."),
}

FIELD_MESSAGES = {
    "invalid_urgency": _("Choose elective, urgent or emergency."),
    "invalid_operation_minutes": _("Give how many minutes it takes, from 5 to 1440."),
    "invalid_operation_time": _("Give the date and time it is booked for."),
    "answer_every_check": _("Answer every check yes, or n/a where it may not apply."),
    "invalid_anaesthesia": _("Choose general, spinal, epidural, regional, local or sedation."),
    "invalid_blood_loss": _("Give the blood lost in millilitres, 0 to 20000."),
    "invalid_theatre_period": _("Give a period of at most a year, the first day before the last."),
}
