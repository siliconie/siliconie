"""What finance's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "account_not_found": _("There is no such account in this book."),
    "account_code_taken": _("Another account here already has this code."),
    "account_in_use": _("Finance books payments to this account, so it stays in use. Rename it instead."),
    "entry_not_found": _("There is no such entry in this book."),
    "entry_already_reversed": _("This entry was reversed already, or is itself a reversal."),
}

FIELD_MESSAGES = {
    "invalid_account_code": _("A code is up to 20 letters, digits, dots or dashes, such as 4200."),
    "invalid_account_name": _("Give the account a name of up to 100 characters."),
    "invalid_account_type": _("Choose asset, liability, equity, income or expense."),
    "memo_too_long": _("Keep this under 200 characters."),
    "invalid_book_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_entry_amount": _("Give an amount of zero or more, with at most two decimals."),
    "too_few_lines": _("An entry needs two lines or more."),
    "too_many_lines": _("An entry has at most 100 lines."),
    "line_one_side": _("Each line is either a debit or a credit, above zero."),
    "entry_unbalanced": _("The debits and the credits must add up to the same amount."),
    "unknown_account": _("A line uses an account that is not in this book, or no longer in use."),
    "wrong_account_type": _("This kind of account cannot be used here."),
}
