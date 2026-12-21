"""Tells finance where repayments made online belong in the books."""
from siliconie.finance.interface.purposes import Purpose
from siliconie.kernel import plugin

from ..application.repaying import PURPOSE


@plugin("credit_repayments", default=True)
class Repayments(Purpose):
    """Against what is owed to the place: the sale was booked already, when it was made on credit."""

    purpose, role = PURPOSE, "receivables"
