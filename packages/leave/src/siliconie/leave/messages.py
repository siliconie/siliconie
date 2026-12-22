"""English texts for leave's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_request": _("There is no such leave request here."),
    "no_such_holiday": _("There is no such holiday here."),
    "too_little_notice": _("This kind of leave needs more notice."),
    "too_long_ago": _("That is too long ago to ask for. Ask HR to record it."),
    "overlaps_leave": _("You already have leave on some of those days."),
    "not_enough_days": _("There are not enough days left of this kind."),
    "request_not_pending": _("That request is no longer waiting."),
    "request_closed": _("This request is closed."),
    "leave_started": _("That leave has started. Ask HR to change it."),
    "own_leave": _("Nobody decides their own leave."),
    "decided_in_flow": _("This request is decided in the place's approval flow."),
}

FIELD_MESSAGES = {
    "no_such_kind": _("There is no such kind of leave here."),
    "kind_archived": _("That kind of leave is no longer offered."),
    "kind_exists": _("There is a kind of leave with that name here already."),
    "invalid_leave_days": _("Give days in halves, such as 1 or 2.5."),
    "invalid_working_days": _("Give the days of the week people work, from 0 (Monday) to 6 (Sunday)."),
    "ends_before_it_starts": _("It ends before it starts."),
    "half_twice": _("A single day cannot start and end at midday."),
    "no_half_days": _("This kind of leave is taken in whole days."),
    "spans_years": _("Ask for each year's days separately."),
    "no_working_days": _("There are no working days in that time."),
    "holiday_exists": _("That day is already a holiday."),
    "invalid_request_status": _("Choose pending, approved, rejected or cancelled."),
    "invalid_answer": _("Answer approve or reject."),
    "invalid_range": _("Choose an end after the start, not too far apart."),
    "leave_not_a_member": _("Only a member of this place can take its leave."),
    "invalid_date": _("This is not a date."),
}
