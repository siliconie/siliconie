"""English texts for search's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_search_source": _("Those things cannot be searched."),
}

FIELD_MESSAGES = {
    "search_words_needed": _("Type at least one word of two letters or more."),
    "search_permission_needed": _("Say who may find it: a permission, or public."),
}
