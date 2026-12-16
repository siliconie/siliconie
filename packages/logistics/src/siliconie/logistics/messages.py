"""What logistics' codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "shipment_not_found": _("There is no such shipment."),
    "parcel_codes_wrong": _("No parcel matches these two codes. Check them with the sender."),
    "zone_not_found": _("There is no such delivery zone."),
    "driver_not_found": _("There is no such driver."),
    "vehicle_not_found": _("There is no such vehicle."),
    "carrier_not_found": _("There is no such carrier, or it does not take deliveries from shops."),
    "carrier_not_listed": _("List the place as a carrier before claiming deliveries."),
    "driver_not_a_member": _("A driver must be a member of the place."),
    "already_a_driver": _("This person already drives for the place."),
    "driver_not_active": _("This driver is not active."),
    "shipment_taken": _("Another carrier already has this shipment."),
    "shipment_not_offered": _("This shipment is not offered to the place."),
    "shipment_left": _("The goods already left: they cannot be called back."),
    "shipment_not_with_driver": _("This shipment is not with a driver."),
    "shipment_cannot_go_back": _("A shipment only moves forward."),
    "shipment_not_picked_up": _("The goods were not picked up yet."),
    "wrong_delivery_code": _("The code does not match: ask the recipient for the code they were given."),
}

FIELD_MESSAGES = {
    "required": _("This is required."),
    "too_long": _("This is too long."),
    "invalid": _("This value is not valid."),
    "invalid_amount": _("Give an amount above zero, with at most two decimals."),
    "invalid_mode": _("Choose a way of travelling: road, motorcycle, bicycle, foot, rail, air, sea or inland water."),
}
