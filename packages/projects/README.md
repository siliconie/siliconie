# siliconie-projects

Projects a place takes on: a new website, a building, a campaign, a research grant. The work itself is kept in
`tasks`; a project gives it a team, milestones, a register of risks and issues, and a budget to spend against.

- **A project** has a name, a code, a description and goals, a priority, start and end dates, and a budget in a
  currency. It moves through `planning`, `active`, `on_hold`, `completed` and `cancelled`; a completed or cancelled
  one only reopens, and nothing else changes while it is closed. The team hears when it starts, stops or ends.
- **The team.** Members of the place join as a `lead`, `member` or `viewer`. Leads run the project (its details,
  status, team, milestones, costs); members work its tasks and raise risks and issues; viewers follow along. A
  project keeps at least one lead. The place's staff (`manage`) run every project.
- **Tasks.** Projects plug in a `tasks.scope` for `projects.project`: the team sees its tasks and board in `tasks`,
  leads and members change them, they can be given to anyone on the team, and none change once it is closed. The
  project shows how they stand (counts, progress, overdue) and the hours logged on them.
- **Milestones**, up to 50, with due dates; tasks can be grouped under one. Marking one reached tells the team.
- **Risks and issues:** a risk might happen (impact and likelihood), an issue already is (impact). Each has a plan,
  an owner on the team and a status (`open`, `handling`, `resolved`). The leads hear of new ones.
- **Costs** recorded against the budget show what is spent, what is left, and whether it went over.
- **Personal data.** An export lists the teams someone is on. Erasing them takes them off teams and off the risks
  they own; the projects stay with the place.

## Errors

`no_such_project`, `no_such_member`, `no_such_milestone`, `no_such_risk`, `no_such_cost`, `not_a_lead`,
`only_viewing`, `project_closed`, `last_lead`; fields: `invalid_severity`, `invalid_project_status`, `invalid_role`,
`invalid_milestone_status`, `invalid_risk_kind`, `invalid_risk_status`, `not_a_member_here`, `team_full`,
`too_many_project_milestones`, `not_on_the_team`, `ends_before_it_starts`, `invalid_currency`, `out_of_range`.
