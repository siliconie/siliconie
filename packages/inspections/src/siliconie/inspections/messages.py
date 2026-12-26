"""English texts for inspections' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_checklist": _("There is no such checklist here."),
    "no_such_inspection": _("There is no such inspection here."),
    "no_such_action": _("There is no such action here."),
    "checklist_retired": _("That checklist is retired."),
    "inspection_submitted": _("That inspection is submitted; it doesn't change."),
    "not_your_inspection": _("Only whoever started an inspection answers it."),
    "inspection_not_finished": _("Answer every item first; use na for what doesn't apply."),
    "action_done": _("That action is done and waiting to be verified."),
    "action_verified": _("That action is verified."),
    "action_not_done": _("That action isn't done yet."),
    "verify_someone_elses_action": _("Someone other than whoever did the action verifies it."),
}

FIELD_MESSAGES = {
    "invalid_checklist_item": _("Each item needs a question, a short unique key and a weight from 0 to 100."),
    "invalid_checklist_kind": _("Choose safety, quality, hygiene, vehicle, environment, handover or other."),
    "invalid_pass_mark": _("A pass mark is from 0 to 100."),
    "invalid_inspection_answer": _("Answer pass, fail or na, with at most 10 photos."),
    "say_what_failed": _("Say what failed."),
    "unknown_checklist_item": _("That item isn't on this checklist."),
    "invalid_about": _("Say the kind and id of what this is about."),
    "due_before_today": _("Choose a due day from today on."),
    "not_in_this_place": _("They aren't a member of this place."),
}
