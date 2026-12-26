"""English texts for sitelogs' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_work_site": _("There is no such site here."),
    "no_such_log": _("There is no such site log here."),
    "site_closed": _("That site is closed."),
    "log_signed": _("That log is signed. The countersigner can send it back."),
    "log_countersigned": _("That log is countersigned; it doesn't change. Add a remark instead."),
    "log_not_signed": _("Sign the log first."),
    "log_is_empty": _("Say who was on site or what was done before signing."),
    "log_is_a_draft": _("Remarks go on a signed log; change the draft instead."),
    "countersign_someone_elses_log": _("Someone other than whoever signed the log countersigns it."),
}

FIELD_MESSAGES = {
    "invalid_log_entry": _("Check that part of the log: names are needed and numbers can't be negative."),
    "invalid_weather": _("Choose sunny, cloudy, rain, heavy_rain, windy or storm."),
    "invalid_delay_cause": _("Choose weather, materials, labour, equipment, design, client, permits, access or "
                             "other."),
    "day_in_the_future": _("A day that hasn't come yet can't be logged."),
    "invalid_period": _("Choose an end after the start, not too far apart."),
    "not_in_this_place": _("They aren't a member of this place."),
}
