# siliconie-positions

Jobs, the positions people hold, who reports to whom, career paths and successors. Any organisation with staff
can use it: a shop, a school, a clinic, a company.

- **Jobs** are the work apart from anyone doing it: a title, what it involves and needs, a family and level, and a
  pay range in a currency. An archived job gets no new positions.
- **Positions** are seats for a job: in the place or a department or branch inside it (`unit`), reporting to
  another position (never, at any distance, to itself), with a `headcount`, a cost centre, and the **roles** their
  holders are given in the place. A position is `open`, `frozen` or `closed`.
- **Who holds a position** comes from a package that plugs in `positions.holders` (see
  `siliconie.positions.interface.holders`), such as `employment`. Shown
  positions list their holders and how many seats are `vacant`. When a position's roles, line, headcount or status
  change, `positions.position.changed` says so, so holders' roles can follow the seat.
- **The chart.** `positions.chart.show` nests every position that is not closed under the one it reports to.
  Members see it with `positions.chart.view`, without roles, cost centres or successors.
- **Career paths** say a position commonly leads to another; **successors** are members named as ready to take a
  position on (`now`, `1_2_years`, `3_years`), seen only with `positions.succession`.
- **With skills.** Where `skills` is installed, a position can need skills (type `position`), and its fit to a
  person or the best-fitting members can be seen.
- **Packages** use `siliconie.positions.interface.api`: `position`, `in_place` and `reports_to`.
- **Personal data.** A person's export has the positions they are named as a successor for; erasing them removes
  those names.

## Errors

`no_such_job`, `no_such_position`, `no_such_path`, `no_such_successor`, `job_archived`, `reporting_loop`; fields:
`invalid_pay`, `pay_range_upside_down`, `invalid_currency`, `invalid_role_code`, `invalid_position_status`,
`invalid_readiness`, `unit_not_inside`, `path_to_itself`, `successor_not_a_member`.
