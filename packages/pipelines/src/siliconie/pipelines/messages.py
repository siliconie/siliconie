"""English texts for pipelines' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_pipeline": _("There is no such pipeline here."),
    "no_such_stage": _("There is no such stage here."),
    "no_such_card": _("There is no such card here."),
    "pipeline_archived": _("The pipeline is archived."),
    "pipeline_has_amounts": _("Cards in this pipeline have amounts, so its currency stays."),
    "pipeline_has_no_won_stage": _("This pipeline has no stage where cards are won."),
    "stage_has_cards": _("The stage has cards, so its kind stays."),
    "needs_an_open_stage": _("A pipeline needs at least one open stage."),
    "card_promoted": _("This card went on in another pipeline. Change that one."),
}

FIELD_MESSAGES = {
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_stage_kind": _("Choose open, won or lost."),
    "invalid_odds": _("Give a whole percent, from 0 to 100."),
    "invalid_card_amount": _("Give an amount of zero or more, with at most two decimals."),
    "stage_names_repeat": _("Each stage needs its own name."),
    "needs_an_open_stage": _("A pipeline needs at least one open stage."),
    "no_such_template": _("Choose sales, leads or hiring."),
    "no_such_open_stage": _("Choose an open stage of this pipeline."),
    "move_cards_first": _("Say an other stage of the same kind for its cards."),
    "promote_to_another": _("Choose another pipeline."),
    "no_such_card": _("There is no such card here."),
    "no_such_stage": _("There is no such stage here."),
    "card_not_a_member": _("Only a member of this place can look after a card."),
}
