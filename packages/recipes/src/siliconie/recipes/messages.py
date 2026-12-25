"""English texts for recipes' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_recipe": _("There is no such recipe here."),
}

FIELD_MESSAGES = {
    "too_many_ingredients": _("A recipe has at most 80 ingredients."),
    "invalid_ingredient": _("Give each ingredient a name, a quantity and a cost per unit."),
    "menu_needs_a_price": _("Give it a price before putting it on the menu."),
    "invalid_target_margin": _("Give a margin of at least 0 and under 100 percent."),
}
