"""English texts for maternity's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_pregnancy": _("There is no such pregnancy here."),
    "no_such_patient": _("There is no such patient here."),
    "not_a_mother": _("That patient's record says they are male."),
    "pregnancy_open_already": _("That patient already has a pregnancy open here."),
    "pregnancy_over": _("That pregnancy has ended."),
}

FIELD_MESSAGES = {
    "give_lmp_or_edd": _("Give the first day of the last period, or the expected day of delivery."),
    "not_a_likely_date": _("That date can't be right: check it was typed correctly."),
    "para_beyond_gravida": _("Births before can't be as many as the pregnancies, this one included."),
    "not_a_likely_value": _("That value can't be right: check it was typed correctly."),
    "invalid_presentation": _("Choose cephalic, breech, transverse or unknown."),
    "give_each_baby": _("Give each baby: sex, weight in grams, Apgar scores and whether alive."),
    "invalid_delivery_mode": _("Choose normal, assisted or caesarean."),
    "invalid_birth_place": _("Choose facility, home or on the way."),
    "invalid_ending": _("Choose miscarriage, ectopic, termination or transferred."),
    "invalid_maternity_period": _("Give a period of at most a year, the first day before the last."),
}
