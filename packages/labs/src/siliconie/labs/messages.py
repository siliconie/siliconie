"""English texts for labs' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_lab_order": _("There is no such lab order here."),
    "no_such_test": _("There is no such lab test here."),
    "no_such_visit": _("There is no such visit here."),
    "no_such_patient": _("There is no such patient here."),
    "not_your_visit": _("Do that at a visit you are seeing."),
    "test_code_taken": _("Another test here has that code."),
    "lab_order_collected": _("The sample for that order is already taken."),
    "lab_order_resulted": _("That order already has results."),
    "lab_order_released": _("Those results are released; they don't change."),
    "lab_order_cancelled": _("That lab order was cancelled."),
    "lab_order_not_collected": _("Take the sample first."),
    "lab_order_not_resulted": _("Enter the results first."),
    "check_someone_elses_results": _("Someone other than whoever entered the results checks and releases them."),
}

FIELD_MESSAGES = {
    "invalid_test_code": _("A test code has capital letters, digits, - or _."),
    "invalid_sample": _("Choose blood, urine, stool, sputum, swab, csf, tissue or other."),
    "invalid_test_kind": _("Choose number or text."),
    "give_the_answers": _("List the answers a text result can be."),
    "not_an_answer": _("That isn't one of the test's answers."),
    "range_upside_down": _("The low end of a range must be below the high end."),
    "not_a_number": _("Give a number."),
    "choose_tests": _("Choose between 1 and 30 tests."),
    "unknown_test": _("One of those tests isn't in the catalogue, or is switched off."),
    "not_on_the_order": _("That test isn't on this order."),
    "every_test_needs_a_result": _("Give a result for every test on the order."),
}
