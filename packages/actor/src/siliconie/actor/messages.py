"""What actor's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "actor_not_found": _("There is no such actor."),
    "actor_exists": _("An actor with this id already exists."),
    "actor_not_active": _("Only an active or archived actor can be archived or restored."),
    "already_represented": _("Something already stands for this."),
    "handle_taken": _("This handle is already taken."),
}

FIELD_MESSAGES: dict[str, str] = {}
