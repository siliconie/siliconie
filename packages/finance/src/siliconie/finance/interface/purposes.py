"""For a package that takes payments whose place in the books is not a matter of taste:

    from siliconie.kernel import plugin
    from siliconie.finance.interface.purposes import Purpose

    @plugin("credit_repayments", default=True)
    class Repayments(Purpose):
        purpose, role = "credit.repay", "receivables"
"""
from ..application.ports import Purpose

__all__ = ["Purpose"]
