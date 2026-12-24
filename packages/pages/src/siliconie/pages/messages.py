"""English texts for pages' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_site_yet": _("This place has no website yet. Start one first."),
    "site_exists": _("This place has a website already."),
    "no_such_page": _("There is no such page."),
    "no_such_site": _("There is no such website."),
    "page_is_home": _("That is the home page. Choose another home page first."),
    "no_pages": _("Add a page first."),
    "choose_a_home_page": _("Choose a home page first."),
    "pages_need_slugs": _("Give every page an address first."),
    "site_not_live": _("The site isn't showing."),
    "site_not_offline": _("The site isn't offline."),
}

FIELD_MESSAGES = {
    "no_such_page": _("There is no such page."),
    "invalid_item_type": _("Choose page or link."),
    "too_many_pages": _("A site has at most 500 pages and links."),
    "slug_taken": _("A page beside it has that address already."),
    "invalid_slug": _("Use lowercase letters, digits and dashes, such as about-us."),
    "invalid_site_template": _("This isn't a website template."),
    "invalid_link_address": _("Give an address starting with https:// or /."),
}
