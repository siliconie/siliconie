"""English texts for prescribing's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_prescription": _("There is no such prescription here."),
    "no_such_visit": _("There is no such visit here."),
    "not_your_visit": _("Prescribe at a visit you are seeing."),
    "allergy_on_record": _("A medicine matches an allergy on the patient's record. Change it, or say why to go "
                           "ahead."),
    "prescription_dispensed": _("That prescription has all been handed out."),
    "prescription_cancelled": _("That prescription was cancelled."),
    "prescription_handed_out": _("Some of that prescription has been handed out already."),
    "no_pharmacy_stock": _("This place keeps no pharmacy stock: hand out medicines without an inventory item."),
}

FIELD_MESSAGES = {
    "invalid_prescription_item": _("Each medicine needs a name, a form, a route and amounts above zero."),
    "say_how_much": _("Give the quantity, or how many times a day and for how many days."),
    "invalid_dispense_line": _("Name each item by its number and give a quantity above zero."),
    "more_than_prescribed": _("That is more than is left to hand out."),
}
