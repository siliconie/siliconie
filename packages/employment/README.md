# siliconie-employment

Staff records and who holds which position: hiring, moves, suspensions and endings, contracts, history and
disciplinary warnings. It needs `positions`, and gives each position's roles (through `authority`) to whoever
holds it.

- **Staff records.** One per person in a place: a staff number (the next `EMP-0001` style one unless given; the
  prefix is a setting), work email and phone, and private details (birth day, national id, emergency contact, a
  note) seen and changed only with `employment.private`. A person who leaves and comes back keeps their record and
  number.
- **Hiring** (`employment.hire`) puts a person in an open position with a free seat, makes them a member of the
  place if they were not one, and gives them the position's roles as the caller, so nobody gives a role above
  their own. Their manager is whoever holds the position theirs reports to, unless given. A first contract can come
  with it.
- **After that.** Move them to another position (roles it does not grant are taken back, its own given), change
  their manager, type (`full_time`, `part_time`, `contract`, `casual`, `intern`) or arrangement (`onsite`,
  `remote`, `hybrid`), suspend them (the seat is kept, the roles taken back) and reactivate them, or end the
  employment with a reason. With no other employment here, they have left. Every step is kept as history.
- **Roles follow the seat.** When a position stops granting a role, its holders lose it on their own. A role it
  newly grants is given by `employment.roles.sync`, run by someone who may give it. A role a person already held
  before they were hired is theirs, not the position's, and stays when they leave.
- **Contracts** (`permanent`, `fixed_term`, `probation`, `internship`, `consultancy`) start as drafts and take
  effect, ending any earlier one. One with an end day ends on its own the day after; some days before (a setting),
  the employee's manager is told, where `notifications` is installed. `employment.contract.ending` lists those
  ending soon.
- **Warnings** (`verbal`, `written`, `final`) are issued with `employment.private`, may expire, and can be
  withdrawn. The employee is told, reads them in their own record and says they have.
- **For staff themselves** (`member`): their record in full, their emergency contact to keep current, the people
  they manage, and acknowledging warnings.
- **Who holds positions.** Employment plugs into `positions.holders`, so positions show their holders and vacant
  seats.
- **Packages** use `siliconie.employment.interface.api`: `of_person`, `employed`, `manager_of`, `team_of` and
  `staff`.
- **Personal data.** A person's export has their records, employments, contracts and warnings. Erasing them clears
  their private details and work contacts; the employer keeps that they were employed, when and where.

## Errors

`no_such_employee`, `no_such_employment`, `no_such_contract`, `no_such_warning`, `no_such_position`,
`position_not_open`, `position_full`, `already_employed`, `employment_not_active`, `employment_not_suspended`,
`employment_ended`, `contract_not_draft`, `contract_over`, `private_details`; fields: `invalid_staff_number`,
`staff_number_taken`, `invalid_staff_status`, `invalid_employment_type`, `invalid_arrangement`,
`invalid_end_reason`, `invalid_contract_kind`, `invalid_warning_level`, `ends_before_it_starts`,
`manager_is_self`, `manager_not_a_member`, `same_position`, `no_such_person`, `invalid_email`, `invalid_phone`,
`invalid_date`.
