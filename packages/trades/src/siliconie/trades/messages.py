"""English texts for trades' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_trade": _("There is no such trade."),
    "trade_not_at_that_stage": _("That trade can't move to that stage from where it is."),
    "trade_not_cancellable": _("That trade can't be cancelled now."),
    "trade_goods_unavailable": _("The goods can't be taken out of their lot."),
    "trade_disputed": _("That trade is disputed; settle the dispute first."),
    "trade_not_disputed": _("That trade isn't disputed."),
}

FIELD_MESSAGES = {
    "no_such_trade_goods": _("There's no such lot here."),
    "more_than_the_goods_hold": _("That's more than the lot holds, or it's used up."),
    "invalid_incoterm": _("Choose an Incoterm: EXW, FCA, FOB, CFR, CIF, DAP, DPU or DDP."),
}
