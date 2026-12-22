"""English texts for affiliates' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_affiliate_program": _("This place has no affiliate program running."),
    "no_such_affiliate": _("There is no such affiliate here."),
    "no_such_commission": _("There is no such commission here."),
    "affiliate_suspended": _("This place has suspended you from its affiliate program."),
    "affiliate_left": _("This affiliate left the program. They can join again."),
    "commission_not_open": _("Only a commission that is not paid, refused or reversed can be refused."),
    "nothing_to_pay": _("Nothing is ready to be paid to this affiliate in that currency."),
    "affiliate_has_no_person": _("This affiliate has no account to pay into."),
    "no_wallets": _("Wallets are not available here."),
    "no_fee_program": _("Only the platform's program on its fees has referred places."),
}

FIELD_MESSAGES = {
    "invalid_commission_rate": _("A rate must be above 0 and at most 90 percent."),
    "invalid_program_days": _("Give a number of days in the range allowed."),
    "invalid_affiliate_code": _("Use 3 to 24 letters, digits and dashes."),
    "invalid_affiliate_status": _("Choose approved or suspended."),
    "invalid_affiliate_payout_method": _("Use cash, bank, mobile_money, wallet or other."),
    "fees_only_at_root": _("Only the platform's own program earns on its fees."),
    "not_a_platform_place": _("Choose a business: a top-level place other than the platform."),
}
