"""English texts for patients' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_patient": _("There is no such patient here."),
    "patient_number_taken": _("Another patient here has that number."),
    "patient_archived": _("That patient's record is archived. Restore it first."),
    "person_already_a_patient": _("That person's account is already linked to another patient here."),
}

FIELD_MESSAGES = {
    "invalid_patient_sex": _("Choose female, male, other or unknown."),
    "invalid_date_of_birth": _("A date of birth can't be in the future or over 130 years ago."),
    "invalid_blood_group": _("Choose A+, A-, B+, B-, AB+, AB-, O+ or O-."),
    "invalid_allergy": _("Each allergy needs a substance, and mild, moderate or severe."),
    "invalid_condition": _("Each condition needs a name."),
    "invalid_icd10": _("That isn't an ICD-10 code, such as J45 or E11.9."),
    "invalid_patient_number": _("A patient number has letters, digits, / . _ or -."),
    "nothing_to_change": _("Say what to change."),
}
