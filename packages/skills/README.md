# siliconie-skills

A place's catalogue of skills, who holds which and how well, what a position, opening or project needs, and the
gaps. Usable for staff, volunteers, students or members of any organisation.

- **The catalogue.** Skills with a category and what they mean, kept with `skills.configure`. An archived skill
  can no longer be claimed or needed.
- **Holding a skill.** Members say what they hold, at a level from 1 (beginner) to 4 (expert), since when, and how
  it is known. Staff with `skills.manage` set it for them, which confirms it; when a member changes the level of a
  confirmed skill, it waits to be confirmed again. `skills.skill.holders` lists who holds a skill, best first.
- **Needs.** A target needs skills at least at a level, required or nice to have. Targets are records of packages
  that plug in `skills.target` (see `siliconie.skills.interface.targets`); `positions` does for `position`.
- **Fit.** `skills.fit.show` says, need by need, whether a person meets it, falls short or lacks it, with a score
  out of 100 (required needs count twice) and whether every required need is met. `skills.fit.rank` ranks the
  members holding any needed skill, ready ones first: for a vacancy or a successor. Members see their own fit with
  `skills.mine.fit`.
- **Packages** use `siliconie.skills.interface.api`: `needs`, `fit`, and `hold` (a training package says a course
  was passed; a higher level held already stays).
- **Personal data.** A person's export has the skills they hold; erasing them removes those.

## Errors

`no_such_holding`, `no_such_need`; fields: `no_such_skill`, `skill_archived`, `skill_exists`, `invalid_level`,
`holder_not_a_member`, `unknown_target_type`, `no_such_target`, `invalid_date`.
