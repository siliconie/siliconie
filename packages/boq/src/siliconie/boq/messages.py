"""English texts for boq's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_bill": _("There is no such bill of quantities here."),
    "no_such_bill_line": _("There is no such line on this bill."),
    "no_such_bill_version": _("There is no such version of this bill."),
    "no_such_offer": _("There is no such offer."),
    "no_such_measurement": _("There is no such measurement here."),
    "boq_archived": _("This bill is archived. Bring it back to change it."),
    "boq_empty": _("Add at least one item first."),
    "boq_lines_unfinished": _("These items need a unit and a quantity, and a rate where provisional:"),
    "boq_has_versions": _("This bill was frozen before, so others may rely on it. Archive it instead."),
    "boq_currency_fixed": _("The currency cannot change once the bill was frozen."),
    "boq_not_frozen": _("Freeze the bill first."),
    "boq_offer_submitted": _("This offer was submitted and cannot change. Make a revision."),
    "boq_offer_not_submitted": _("Submit the offer first."),
    "boq_offer_revised": _("This offer already has a newer revision."),
    "boq_offer_incomplete": _("These items are left out, or offered at less than was asked:"),
    "boq_offer_other_bill": _("This offer is for another bill."),
    "boq_offers_other_version": _("Only submitted offers against the same version can be compared."),
    "boq_measurement_open": _("Finish or remove the measurement already started first."),
    "boq_measured_elsewhere": _("This work is measured through its contract."),
    "boq_measurement_final": _("This measurement is finished. Correct it with the next one."),
    "boq_over_measured": _("These lines are measured beyond the bill:"),
    "boq_no_rate": _("These lines have no agreed rate:"),
    "boq_measured_line_removed": _("A line already measured is not in the latest version. Put it back, at the "
                                   "quantity that was done if need be, and freeze again."),
}

FIELD_MESSAGES = {
    "invalid_boq_quantity": _("Give a quantity with at most 4 decimal places; 0 for an item that is rate only."),
    "invalid_boq_rate": _("Give a rate from 0 with at most 2 decimal places."),
    "invalid_boq_currency": _("Use a three-letter currency code, such as TZS."),
    "invalid_boq_spec": _("Each spec needs its own key, a way to check it and a value that fits."),
    "invalid_boq_workings": _("Each row of workings needs its values and what they come to."),
    "boq_rate_only_higher": _("The rate of an item that is rate only cannot go up: the total would not show it."),
    "invalid_boq_kind": _("A line is a section or an item."),
    "invalid_boq_section": _("Choose a section of this bill, and a line in that section."),
    "invalid_boq_level": _("A section can go only one level below the section before it."),
    "invalid_boq_status": _("Choose active or archived."),
    "invalid_boq_offer": _("Give each item a rate once. Provisional items are set by the bill's owner."),
    "invalid_boq_measurement": _("Give quantities for items of the frozen version."),
    "boq_offer_over_quantity": _("An offer cannot be for more than was asked."),
    "boq_section_has_no_price": _("A section has no unit, quantity, rate, specs or workings of its own."),
    "boq_too_deep": _("Sections go at most 4 deep."),
}
