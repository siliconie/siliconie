# siliconie-training

Courses and sessions, enrolments and requests, and completion with certificates and skills. For staff training,
but also volunteers', members' or students' — any course a place runs or sends people to.

- **Courses** (`training.manage`) have a provider, a mode (in person, online, self-paced or blended), hours, a cost,
  maybe a pass mark out of 100, skills held once passed (with `skills`), and a certificate kept once passed, which
  may last a number of months (with `credentials`). A retired course takes no new enrolments; those under way
  finish.
- **Sessions** run a course at a time and place, with a trainer and maybe a number of seats. Cancelled, those in it
  stay enrolled in the course for another session.
- **Enrolments.** HR enrol up to 200 people at once, maybe in a session and with a day it must be done by; they are
  told, and reminded a week before it is due. Members ask to join courses open to requests; their manager (with
  `employment`) or HR approves or declines with a reason, never their own. People withdraw from what they have not
  finished.
- **Finishing.** HR record completed or failed: with a pass mark the score decides. Passing keeps the course's
  skills, confirmed, and its certificate for the person. Trainees then rate the course from 1 to 5; a course shows
  its average and how many are overdue.
- With `notifications`, people are told when enrolled, of the answer to a request, a week before it is due and how
  they did; managers of requests from their team.
- **Packages** use `siliconie.training.interface.api`: `completed`.
- **Personal data.** A person's export has their enrolments, scores and what they said. Erasing them clears why
  they asked and their comments; what they completed stays with the place.

## Errors

`no_such_course`, `course_retired`, `no_such_session`, `session_finished`, `session_full`, `no_such_enrolment`,
`course_closed_to_requests`, `already_in_course`, `decide_your_own`, `not_requested`, `enrolment_finished`,
`not_in_course`, `not_finished`; fields: `invalid_course_mode`, `invalid_course_hours`, `invalid_pay`,
`invalid_currency`, `invalid_pass_mark`, `invalid_score`, `invalid_course_skills`, `no_such_skill`,
`invalid_certificate`, `ends_before_it_starts`, `invalid_seats`, `invalid_session_status`, `invalid_people`,
`due_in_the_past`, `training_not_a_member`, `invalid_rating`.
