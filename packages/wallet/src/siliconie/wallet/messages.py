"""English texts for wallet's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_wallet": _("There is no such wallet."),
    "no_such_top_up": _("There is no such top-up."),
    "no_such_wallet_payment": _("This was not paid from a wallet."),
    "wallet_not_ready": _("Wallets are not open yet."),
    "wallet_frozen": _("This wallet is frozen. Ask support."),
    "wallet_over_limit": _("A wallet may not hold that much."),
    "wallet_none": _("You have no wallet in this currency yet. Top one up first."),
    "wallet_short": _("There is not enough in your wallet."),
}

FIELD_MESSAGES = {
    "wallet_bad_amount": _("Give an amount above zero with at most two decimals."),
}
