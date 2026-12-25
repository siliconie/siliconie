"""English texts for kitchen's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_kitchen_order": _("There is no such order here."),
    "order_cannot_move_so": _("An order can't go back, or move on after it's served or cancelled."),
    "paid_order_not_cancelled": _("A paid order can't be cancelled."),
    "kitchen_order_cancelled": _("That order is cancelled."),
    "kitchen_order_paid": _("That order is paid already."),
}

FIELD_MESSAGES = {
    "invalid_order_lines": _("Give each line a dish and a quantity, at most 60 lines."),
    "no_such_dish": _("A dish isn't one of the place's recipes, or it's off."),
    "invalid_order_channel": _("Choose dine_in, takeaway or delivery."),
    "invalid_order_status": _("Choose preparing, ready, served or cancelled."),
    "invalid_order_method": _("Choose cash, mobile_money, card or other."),
}
