"""What storage's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "file_not_found": _("There is no such file."),
    "storage_provider_not_found": _("No storage provider of that name is installed."),
    "storage_not_set_up": _("No storage provider is set up here yet, so files cannot be kept."),
}

FIELD_MESSAGES = {
    "invalid_file_name": _("Give the file a name."),
    "invalid_type": _("This is not a file type, such as image/png."),
    "type_not_allowed": _("Files of this type cannot be kept here."),
    "empty": _("The file is empty."),
    "too_large": _("The file is larger than allowed here."),
    "invalid_purpose": _("A purpose is a name such as form.answer."),
    "not_uploaded": _("The file's bytes have not arrived yet."),
    "size_mismatch": _("The file that arrived is not the size given: upload it again."),
    "not_ready": _("The file has not finished uploading."),
    "not_set_up": _("This provider is not set up here yet: give it its credentials first."),
    "test_failed": _("The provider did not keep the test bytes: check its settings."),
}
