# siliconie-payroll

Pay runs from what people are paid in `siliconie-compensation`.

- **Deductions** are a place's rules: a percentage, a fixed amount, or progressive bands (like PAYE), on gross pay
  or on taxable pay. Some come off before tax (like the employee's NSSF); some are paid by the employer on top (like
  the employer's NSSF, SDL or WCF). `payroll.deduction.template` adds Tanzania mainland's PAYE, NSSF, SDL and WCF;
  check the rates before the first run.
- **A run** covers a period for the place's staff. It works out each payslip: earnings (base pay and allowances in
  force on the last day, as a month, and bonuses paid in the period), deductions, what the employer adds, and net
  pay. While it is a draft it can be worked out again.
- **Approval** is by someone other than whoever prepared it, and never by someone whose own pay is in it (a place run
  by one person can switch this off with `payroll.one_person`). Once approved, it is marked paid with a reference.
- **Payslips** are seen by each person once the run is approved; they are told it is ready, without amounts.

A person paid in another currency than the run's, or with no base pay, is listed with what was left out.
