"""English texts for compensation's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_change": _("There is no such pay proposal here."),
    "change_open": _("There is a base pay proposal for them waiting already."),
    "change_decided": _("That proposal was decided or taken back."),
    "approve_someone_else": _("Someone else decides this: not who proposed it, nor who is paid."),
    "line_ended": _("That line has ended already."),
    "pay_overlaps": _("They have base pay starting on or after that day: end it first."),
    "no_such_benefit_plan": _("There is no such benefit plan here."),
    "plan_retired": _("That benefit plan is retired."),
    "plan_by_hr": _("HR enrol people in this plan."),
    "already_in_plan": _("They are in this plan already."),
    "no_such_benefit": _("There is no such benefit here."),
    "benefit_ended": _("That benefit has ended."),
}

FIELD_MESSAGES = {
    "compensation_not_a_member": _("Only a member of this place can be paid here."),
    "not_in_your_team": _("You only do this for the people you manage."),
    "invalid_change_kind": _("Choose base, allowance, bonus or end."),
    "no_such_line": _("They have no such pay line here."),
    "invalid_end_day": _("End it on or after it starts, and before it would end anyway."),
    "invalid_pay": _("Give an amount of zero or more, with at most two decimals."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_frequency": _("Choose hourly, daily, weekly, fortnightly, monthly or yearly."),
    "ends_before_it_starts": _("It ends before it starts."),
    "invalid_reason": _("Choose hire, raise, promotion, adjustment, correction, bonus or allowance."),
    "invalid_benefit_type": _("Choose health, pension, life, dental, transport, education, meals or other."),
    "invalid_share": _("Give a share from 0 to 100 percent."),
    "too_many_dependants": _("Name only as many dependants as the plan allows, each with a name."),
}
