# siliconie-roster

Who works where and when.

- **Crew**: members of a place it gives work to, with a name and phone for the work and skills (`driver`,
  `motorcycle`, `captain`...). Taking someone off the crew keeps their record.
- **Shifts**: when a crew member works (at most 24 hours, never overlapping), maybe with an asset they use.

Staff use `roster.crew.*` and `roster.shift.*`; people see their own with `roster.shift.mine`. Packages use
`siliconie.roster.interface.api` (logistics keeps its drivers here).
