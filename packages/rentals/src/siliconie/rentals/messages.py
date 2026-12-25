"""English texts for rentals' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_property": _("There is no such property here."),
    "no_such_unit": _("There is no such unit here."),
    "no_such_lease": _("There is no such lease here."),
    "no_such_charge": _("There is no such charge here."),
    "property_has_tenants": _("Units of that property are let. End their leases first."),
    "unit_is_let": _("That unit is let. End its lease first."),
    "unit_not_vacant": _("That unit isn't vacant."),
    "lease_ended": _("That lease has ended."),
    "charge_not_open": _("That charge is already paid or called off."),
    "charge_has_payments": _("Something was paid on that charge, so it can't be called off."),
}

FIELD_MESSAGES = {
    "invalid_property_kind": _("Choose apartments, house, commercial, hostel, land or other."),
    "invalid_unit_status": _("Choose vacant or maintenance."),
    "invalid_charge_kind": _("Choose utility or other."),
    "invalid_rent_month": _("A month looks like 2026-12."),
    "ends_before_it_starts": _("It ends before it starts."),
    "keep_above_deposit": _("You can't keep more than the deposit that was paid."),
}
