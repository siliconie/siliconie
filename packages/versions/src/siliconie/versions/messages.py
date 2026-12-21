"""English texts for versions' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_repository": _("There is no such repository here."),
    "no_such_revision": _("There is no such revision here."),
    "no_such_branch": _("There is no such branch here."),
    "no_such_version_item": _("This item is not in that revision."),
    "no_such_content": _("There is no such content here."),
    "no_such_edition": _("There is no such edition here."),
    "no_such_version_file": _("There is no such file here."),
    "versions_archived": _("This is archived. Bring it back to change it."),
    "versions_archive_first": _("Archive it first."),
    "versions_kind_missing": _("The app that made this is not installed, so it can only be read."),
    "versions_no_files": _("Files cannot be kept here: no storage is installed."),
    "versions_out_of_date": _("Somebody saved since you opened this. Look at what changed, then save again."),
    "versions_nothing_changed": _("Nothing changed."),
    "versions_nothing_saved": _("Nothing was saved here yet."),
    "versions_branch_closed": _("This branch is closed."),
    "versions_branch_protected": _("Only managers save to this branch. Save to one of your own."),
    "versions_not_your_branch": _("Only a manager, or whoever started the branch, can do this."),
    "versions_main_stays": _("The main branch cannot be closed."),
    "versions_too_many_branches": _("There are too many open branches. Close some first."),
}

FIELD_MESSAGES = {
    "versions_share_options": _("Choose a branch or a revision of this repository that has it."),
    "versions_kind_unknown": _("There is no such kind of repository."),
    "versions_unknown_change": _("A change is add, update, move, remove or restore."),
    "versions_item_type_unknown": _("This kind of repository has no such type of item."),
    "versions_no_body": _("This type of item has no text of its own."),
    "versions_wrong_place": _("This type of item cannot go there."),
    "versions_not_a_sibling": _("Choose an item under the same parent."),
    "versions_inside_itself": _("An item cannot go inside itself."),
    "versions_has_children": _("There are items under this one. Say whether to remove or keep them."),
    "versions_not_there_then": _("The item was not in that revision."),
    "versions_file_unknown": _("Upload the file here first."),
    "versions_too_many_items": _("This holds at most 5000 items."),
    "versions_too_deep": _("Items go at most 12 levels deep."),
}
