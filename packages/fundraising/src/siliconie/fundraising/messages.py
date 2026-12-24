"""English texts for fundraising's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_campaign": _("There is no such campaign here."),
    "no_such_gift": _("There is no such gift here."),
    "no_such_milestone": _("There is no such milestone here."),
    "campaign_not_draft": _("Only a draft campaign can be launched."),
    "campaign_not_open": _("That campaign is not taking gifts."),
    "campaign_not_launched": _("That campaign has not been launched."),
    "campaign_closed": _("That campaign has closed."),
    "campaign_cancelled": _("That campaign was called off."),
    "campaign_has_gifts": _("People have given to this campaign. Close it instead."),
    "currency_fixed": _("A campaign's currency can't change once it is launched."),
    "milestone_spent": _("That milestone was marked spent."),
    "gift_not_received": _("Only a received gift can be refunded."),
    "refund_failed": _("The refund didn't go through. Refund it by hand and record it."),
    "online_gifts_unavailable": _("This place can't take gifts online yet."),
}

FIELD_MESSAGES = {
    "invalid_campaign_status": _("Choose draft, live, closed or cancelled."),
    "invalid_campaign_visibility": _("Choose place or everyone."),
    "invalid_gift_status": _("Choose pending, received, failed or refunded."),
    "set_a_goal": _("Set a goal above zero."),
    "below_raised": _("More than that has been raised already."),
    "below_minimum": _("This is below the least amount."),
    "end_passed": _("Its end date has passed."),
    "too_many_amounts": _("Suggest at most six amounts."),
    "too_many_milestones": _("A campaign has at most 20 milestones."),
    "invalid_way": _("Choose cash, bank or other."),
    "say_who_gave": _("Choose a person or give the giver's name."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "out_of_range": _("This number is out of range."),
}
