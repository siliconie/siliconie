"""English texts for attendance's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_day": _("There is no such day kept here."),
    "no_such_claim": _("There is no such overtime here."),
    "no_such_sheet": _("There is no such timesheet here."),
    "already_checked_in": _("You are checked in already. Check out first."),
    "day_already_kept": _("Today is kept for you already. Ask HR to change it."),
    "not_checked_in": _("You are not checked in."),
    "forgot_to_check_out": _("You checked in too long ago. Ask HR to set when you left."),
    "day_on_a_sheet": _("That day is on a timesheet that was sent or approved."),
    "no_finished_day": _("Check out of that day before asking for overtime."),
    "more_than_worked": _("That is more than you worked beyond a normal day."),
    "overtime_exists": _("You asked for overtime on that day already."),
    "claim_not_pending": _("That is no longer waiting."),
    "own_claim": _("Nobody decides their own overtime or timesheet."),
    "sheet_overlaps": _("You have a timesheet for some of those days already."),
    "sheet_sent": _("That timesheet was sent already."),
    "sheet_not_sent": _("That timesheet is not waiting to be decided."),
    "sheet_not_approved": _("Only an approved timesheet can be sent back."),
}

FIELD_MESSAGES = {
    "attendance_not_a_member": _("Only a member of this place has attendance here."),
    "invalid_clock": _("Give a time of day such as 08:00."),
    "invalid_period": _("Choose an end after the start, not too far apart."),
    "invalid_day_status": _("Choose present, late, half_day or absent."),
    "out_before_in": _("They left before they came."),
    "day_too_long": _("A day is at most 24 hours."),
    "absent_with_times": _("Someone absent has no check-in."),
    "not_that_day": _("The check-in is on another day."),
    "in_the_future": _("A timesheet cannot go past today."),
    "invalid_answer": _("Answer approve or reject."),
}
