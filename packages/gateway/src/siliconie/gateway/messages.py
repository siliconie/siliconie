"""What the gateway's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "transaction_not_found": _("You have no transaction with this reference here."),
    "reference_taken": _("You used this reference already, for another kind of transaction."),
    "not_a_collection": _("Only money you collected can be refunded."),
    "service_account_not_here": _("There is no such service account in this place."),
    "client_not_found": _("This service account is not a client of the gateway here."),
    "delivery_not_found": _("There is no such callback here."),
    "delivery_pending": _("This callback is still being sent."),
}

FIELD_MESSAGES = {
    "invalid_reference": _("A reference is up to 100 letters, digits, dots, colons or dashes."),
    "invalid_gateway_method": _("Choose mobile_money or card."),
    "invalid_return_url": _("Give an https address to come back to."),
    "unknown_gateway_permission": _("Choose among gateway.read, gateway.collect, gateway.pay_out and gateway.refund."),
    "invalid_callback_url": _("Give an https address."),
}
