# siliconie-ballots

Votes, polls and elections for any group: a club's motion, a board's decision, a school's prefect election, a
cooperative's AGM or a quick poll of the team.

- **A ballot** is a **poll** (advisory), a **vote** (a decision; Yes and No unless other options are given) or an
  **election** (each option is a member standing as a candidate). It has 2 to 50 options, and voters pick **one** or
  **many** (up to `most`). `seats` says how many options win.
- **Who may vote:** everyone who is a member of the place when it opens, or the people **listed**. It is fixed when
  voting opens, so joining later gives no vote.
- **Secret or open.** In a secret ballot (the default) each ballot paper names nobody: staff see who voted and
  when, never what anyone chose, and nobody can find out later. Papers keep no time and their ids are random, so
  they can't be matched to when someone voted. A secret paper stands as cast. In an open ballot, people may change
  their choice while voting is open, and see what they chose.
- **Opening and closing.** A draft opens now, or at its `opens_at`; it closes by hand or at its `closes_at`. A
  day before it closes, those who haven't voted are reminded. Staff can call it off, saying why.
- **Results.** Turnout, each option's votes and share, and the winners. With a **quorum** (a percentage of those who
  may vote), too few votes means no result stands. A tie for the last seat names no winner for it. Voters see the
  count only once it closes, unless `live` shows it while open; staff always see it.
- With `notifications`, voters hear when voting opens, closes or is called off, and get the reminder.
- **Personal data.** An export lists the ballots someone could vote in and whether they did, and their choices in
  open ballots. Erasing them unnames their open choices; the counts stay. Secret choices were never theirs.

## Errors

`no_such_ballot`, `ballot_not_draft`, `ballot_not_open`, `ballot_closed`, `ballot_cancelled`, `not_a_voter`,
`already_voted`; fields: `invalid_ballot_kind`, `invalid_ballot_choice`, `invalid_ballot_voters`,
`invalid_ballot_status`, `invalid_quorum`, `two_options_at_least`, `too_many_options`, `options_repeat`,
`invalid_option`, `invalid_winners`, `invalid_most`, `candidates_are_people`, `candidate_not_a_member`,
`voter_not_a_member`, `too_many_voters`, `name_the_voters`, `closes_before_it_opens`, `closing_passed`,
`no_such_option`, `choose_an_option`, `too_many_chosen`.
