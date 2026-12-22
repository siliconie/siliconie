# siliconie-compensation

Pay, allowances and bonuses changed with a second pair of eyes, and benefit plans with enrolment. For staff pay,
but also stipends, retainers or any regular payment a place makes to people.

- **Pay lines.** What someone is paid here is a set of lines: base pay (one at a time), allowances (such as housing
  or transport, maybe until a day), and bonuses paid once. Each has an amount, a currency and how often it is paid;
  a month's worth is counted by currency (bonuses aside).
- **Proposals.** Pay only changes through a proposal: a new line, or the end of one, from a day. Someone with
  `compensation.approve` approves it, never who proposed it nor who is paid; declining needs a reason. One base pay
  proposal waits per person. A raise from a later day ends the current base pay the day before. Base pay outside
  the pay range of the person's job (with `positions` and `employment`) is flagged.
- **One-person places** may turn `compensation.two_person` off: an approver's own proposals then apply at once,
  except about themselves.
- **Managers** propose raises, bonuses and allowances for their team (`compensation.team.*`) without seeing anyone's
  pay; HR decide.
- **People** see their own pay, its history and their benefits (`compensation.mine.*`).
- **Benefit plans**: health, pension, life, dental, transport, education, meals or other, with a provider, a monthly
  cost, the place's share, and how many dependants a person may add. HR enrol people; members join plans open to
  them and leave them. A retired plan takes nobody new.
- With `notifications`, people hear that their pay changed or a benefit started, and proposers that a proposal was
  declined. Amounts never go in notices or events.
- With `appraisals`, a person's pay shows how they were last rated.
- **Packages** such as a future payroll use `siliconie.compensation.interface.api`: `pay_on` and `bonuses`.
- **Personal data.** A person's export has their pay lines and benefits. Erasing them clears their dependants'
  names; pay records stay with the place, which must keep them.

## Errors

`no_such_change`, `change_open`, `change_decided`, `approve_someone_else`, `line_ended`, `pay_overlaps`,
`no_such_benefit_plan`, `plan_retired`, `plan_by_hr`, `already_in_plan`, `no_such_benefit`, `benefit_ended`;
fields: `compensation_not_a_member`, `not_in_your_team`, `invalid_change_kind`, `no_such_line`, `invalid_end_day`,
`invalid_pay`, `invalid_currency`, `invalid_frequency`, `ends_before_it_starts`, `invalid_reason`,
`invalid_benefit_type`, `invalid_share`, `too_many_dependants`.
