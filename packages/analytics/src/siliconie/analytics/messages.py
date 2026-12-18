"""English texts for analytics' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "experiment_code_taken": _("There is an experiment with that code already."),
    "no_such_experiment": _("There is no such experiment."),
}

FIELD_MESSAGES = {
    "invalid_consent": _("Choose essential, analytics or personalisation."),
    "invalid_event_kind": _("Analytics does not take this kind of event."),
    "invalid_event_time": _("Send events within two days of when they happened."),
    "invalid_event_component": _("Name a component with lower-case words joined by dots, such as market.card."),
    "invalid_subject": _("Give both what kind of thing it is and its id."),
    "invalid_props": _("Give up to 12 short values, named with lower-case words."),
    "invalid_query": _("Give what was searched for."),
    "invalid_event_number": _("Give a whole number from 0 to 100000."),
    "not_for_this_event": _("This kind of event does not carry this."),
    "too_many_events": _("Send at most 50 events at a time."),
    "invalid_report_days": _("Choose from 1 to 366 days."),
    "invalid_export": _("Export items or searches."),
    "invalid_variants": _("Give 2 to 6 versions, each with its own code and a weight from 1 to 100."),
    "invalid_experiment_code": _("Use 2 to 40 lower-case letters, digits, dashes and underscores."),
}
