# siliconie-appraisals

Review cycles with self, manager and peer reviews, feedback any time, and improvement plans. For staff reviews, but
also volunteers', students' or contractors' — anyone a place reviews over a period.

- **Cycles** (`appraisals.manage`) review a period, are due by a day, and ask questions: ratings on a scale of 3,
  4, 5 or 10, and written answers (a default set asks how well they did, what went well and what to do better).
  They name the people they review, or everyone on the staff (with `employment`).
- **Opening** a cycle makes each person's self review and manager review (their manager from `employment`), with
  their goals due in the period as they stood (with `goals`). Reviews nobody was found for wait for HR, who write
  them or give them to someone. Three days before it is due, everyone with reviews still to write is reminded.
- **Peers.** In a cycle that has them, the person, their manager or HR ask up to five peers.
- **Writing.** Reviewers keep answers as they go and send when done; every rating must be answered, and a review
  sent cannot change. Its rating is the average of its ratings. A closed cycle takes no more.
- **Who sees what.** HR see all; a reviewer what they write; a manager their team's; the person their self review
  and their manager's once sent, which they acknowledge and may answer. Peers' reviews are not shown to the
  person.
- **Feedback** any time, praise or a suggestion, to any member; shown to them, and to their manager if the giver
  says so.
- **Improvement plans.** HR, or a manager for their team, set why, by when and what to do; one open plan per
  person. The manager ticks off what is done and closes it as passed, extended, failed or cancelled; the person
  acknowledges it. Plans and feedback need `appraisals.plans` to see as HR.
- With `notifications`, people are told when they have a review to write, when their manager's review is ready,
  of new feedback and of a plan started for them; managers when someone sends their self review.
- **Packages** use `siliconie.appraisals.interface.api`: `ratings` (for compensation).
- **Personal data.** A person's export has reviews by and about them, feedback and plans. Erasing them clears
  what they wrote of others and their answers back; reviews and plans about them stay with the place.

## Errors

`no_such_cycle`, `no_such_review`, `no_such_plan`, `cycle_opened`, `cycle_not_open`, `nobody_to_review`,
`review_sent`, `review_not_sent`, `not_your_review`, `no_peer_reviews`, `too_many_peers`, `already_acknowledged`,
`plan_open`, `plan_closed`; fields: `appraisals_not_a_member`, `ends_before_it_starts`, `due_in_the_past`,
`invalid_review_kinds`, `invalid_questions`, `invalid_scale`, `invalid_answers`, `rating_out_of_scale`,
`ratings_missing`, `reviews_themselves`, `not_in_cycle`, `feedback_to_yourself`, `invalid_feedback_kind`,
`invalid_items`, `invalid_plan_outcome`, `not_in_your_team`.
