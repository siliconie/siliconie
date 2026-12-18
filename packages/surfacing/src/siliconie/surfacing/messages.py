"""What surfacing's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "listing_not_found": _("There is no such listing."),
    "source_not_found": _("There is no such thing to list here."),
    "file_not_found": _("There is no such file."),
    "collection_not_found": _("There is no such collection."),
    "promotion_not_found": _("There is no such featured slot."),
    "storefront_not_found": _("There is no such shop."),
    "cannot_list": _("You may not list this."),
    "cannot_publish_here": _("You may not show listings there."),
    "cannot_look_here": _("Only members may look in there."),
    "sign_in_first": _("Sign in to see this."),
    "source_not_listable": _("This cannot be shown now, for example because it is archived."),
    "listing_taken_down": _("The platform took this listing down."),
    "listing_not_taken_down": _("This listing was not taken down."),
    "listing_not_in_space": _("The listing must be live in that space first."),
    "too_many_collections": _("A place may keep at most 50 collections."),
}

FIELD_MESSAGES = {
    "required": _("This is required."),
    "too_long": _("This is too long."),
    "too_many": _("There are too many of these."),
    "invalid_match": _("Say which variants this is for with a name and a value, such as colour: Red."),
    "invalid": _("This value is not valid."),
    "invalid_date": _("This is not a date."),
    "invalid_price": _("Give a price of zero or more, with at most two decimals."),
    "not_found": _("There is no such thing here, or you may not see it."),
    "out_of_range": _("This number is out of range."),
    "before_start": _("The end must come after the start."),
    "unknown_source": _("Nothing of this kind can be listed."),
    "unknown_space": _("There is no such space."),
    "listing_not_found": _("There is no such listing."),
}
