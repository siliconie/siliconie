# siliconie-goals

Goals for people and places, nested across places, with measures, check-ins and progress that rolls up. For staff
objectives, but also a school's targets, a shop's sales goals or a club's plans.

- **A goal** has a title, a description, a start and due day, and is a person's or the place's own. It can serve a
  bigger goal here or in a place above (a branch's goal serving the company's), at most six deep and never in a
  loop. It is **private** (the person, their manager and HR) or shown to the whole **place**.
- **Measures** (key results, up to ten): a number from a start toward a target, either way (sales up, complaints
  down), or something done or not, each with a weight.
- **Progress** comes from the measures, else from the goals under it (by their weights), else is set by hand at
  check-ins. It rolls up the tree as it changes.
- **Check-ins** set measures' values, say how sure the person is (on track, at risk, off track) and keep a note.
- **Agreeing.** A member drafts their own goal and proposes it; their manager (with `employment`) or HR agrees it
  or sends it back with a reason. Agreed, it is no longer theirs to change. Managers set goals for their team, and
  HR for anyone, agreed at once. `goals.self_set` turns members' own drafting off.
- **Closing.** A member says their goal is done; managers and HR may also say it was missed or dropped, or reopen
  it. A goal with goals under it cannot be removed.
- **Seeing it.** `goals.tree.show` for HR; `goals.place.list` for members: what everyone works toward, and what
  theirs can serve.
- With `notifications`, managers hear of proposals, and people when a goal is agreed for them or sent back.
- **Packages** use `siliconie.goals.interface.api`: `of_person` (for appraisals).
- **Personal data.** A person's export has their goals and check-ins. Erasing them clears what they wrote; the goals
  stay with the place, as its record of work agreed.

## Errors

`no_such_goal`, `no_such_measure`, `goals_set_by_managers`, `goal_closed`, `goal_agreed`, `goal_not_draft`,
`goal_not_proposed`, `goal_not_active`, `goal_not_closed`, `own_goal`, `ask_your_manager`,
`goal_has_goals_under_it`, `too_many_measures`, `progress_is_worked_out`; fields: `no_such_parent`,
`parent_closed`, `parent_loop`, `goal_too_deep`, `due_before_start`, `invalid_goal_visibility`,
`invalid_goal_status`, `invalid_measure_kind`, `invalid_confidence`, `invalid_measure_number`, `not_in_your_team`,
`goals_not_a_member`.
