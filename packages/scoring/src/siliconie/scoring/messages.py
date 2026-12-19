"""English texts for scoring's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_scoring_sheet": _("There is no such score sheet here."),
    "no_such_scoring_entry": _("There is no such entry on this sheet."),
    "no_such_scorer": _("This person does not score this sheet."),
    "scoring_owned_elsewhere": _("This sheet belongs to something else, such as a tender. Change it there."),
    "scoring_not_open": _("Open the sheet first."),
    "scoring_open": _("The sheet is open, so this is fixed."),
    "scoring_finished": _("This sheet is finished and no longer changes."),
    "scoring_weights_not_100": _("The weights must add up to 100."),
    "scoring_no_entries": _("There is nothing to score on this sheet."),
    "scoring_too_few_scorers": _("More people must score this sheet."),
    "scoring_unfinished": _("Not everyone has handed in their scores."),
    "scoring_values_missing": _("Some entries have no value for a measured criterion."),
    "scoring_entry_out": _("This entry is already out."),
    "scoring_already_scorer": _("This person was already named for this sheet."),
    "scoring_not_scorer": _("You no longer score this sheet."),
    "scoring_handed_in": _("You handed in your scores. Take them back to change them."),
    "scoring_not_handed_in": _("You have not handed in your scores."),
    "scoring_scores_missing": _("Score every entry on every criterion first."),
}

FIELD_MESSAGES = {
    "invalid_scoring_criterion": _("Each criterion has a title, a weight and how it is scored."),
    "invalid_scoring_key": _("Use a short key of small letters, numbers and _, once on the sheet."),
    "invalid_scoring_kind": _("Choose scored, lowest or highest."),
    "invalid_scoring_weight": _("Give a weight above 0 and at most 100."),
    "invalid_scoring_points": _("Give points that fit, with at most 2 decimal places."),
    "invalid_scoring_percent": _("Give a percentage from 0 to 100."),
    "invalid_scoring_value": _("Give a value above 0 for a measured criterion."),
    "invalid_scoring_mark": _("Give points from 0 to the criterion's maximum."),
    "scoring_measured_has_no_points": _("A measured criterion has no maximum or pass mark."),
}
