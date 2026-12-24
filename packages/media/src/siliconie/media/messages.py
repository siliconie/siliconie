"""English texts for media's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_asset": _("There is no such asset in the library."),
    "no_such_folder": _("There is no such folder here."),
    "asset_exists": _("That file is in the library already."),
    "asset_in_use": _("Something still shows this asset. Remove it there first, or remove it anyway."),
    "folder_not_empty": _("Empty the folder first."),
}

FIELD_MESSAGES = {
    "no_such_folder": _("There is no such folder here."),
    "no_such_file": _("Upload the file to the library first."),
    "file_not_ready": _("The file hasn't finished uploading."),
    "folder_exists": _("There is a folder with that name here already."),
    "folder_loop": _("A folder can't go inside itself."),
    "too_many_folders": _("A library has at most 500 folders."),
    "invalid_media_kind": _("Choose image, video, audio, document or other."),
    "too_deep": _("Records cannot sit this many levels deep."),
    "too_many_tags": _("Use at most 10 tags."),
}
