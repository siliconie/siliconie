"""English texts for ai's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "people_only": _("Only a person can ask AI for help."),
    "no_consent": _("You haven't agreed to AI help here."),
    "ai_off_here": _("AI help is switched off in this place."),
    "task_not_allowed": _("This place doesn't allow AI for that."),
    "consent_needed": _("Agree to AI help here first."),
    "ai_hourly_limit": _("You've asked AI for help many times this hour. Try again later."),
    "monthly_limit_reached": _("This place has used all its AI help for this month."),
    "no_such_draft": _("There is no such draft."),
    "draft_not_ready": _("This draft can't be used."),
}

FIELD_MESSAGES = {
    "invalid_task": _("Choose write, summarise, translate, rewrite, classify or read."),
    "invalid_labels": _("Give between 2 and 30 labels."),
    "invalid_image": _("Give JPEG, PNG, WebP or GIF pictures."),
    "image_too_large": _("Each picture can be at most 5 MB."),
    "too_many_images": _("Give at most five pictures."),
}
