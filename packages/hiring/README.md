# siliconie-hiring

Job openings, a public jobs page, candidates and applications through stages, interviews and offers. For staff, but
also volunteers, interns or anyone a place takes on through a selection.

- **Openings** (`hiring.manage`) have a title, maybe one of the place's positions (with `positions`), a
  description, where, the kind of work, how many to hire, a pay range, a closing day, questions everyone applying
  answers, a hiring manager, and their own stages (by default applied, screening, interview, offer). They go from
  draft to open, on hold, closed, or filled once enough people are hired.
- **A jobs page.** Anyone reads a place's open, public jobs and applies (`hiring.jobs.*`), signed in or not, with
  limits per address. Someone signed out naming another candidate's email adds an application but changes nothing
  of theirs. Signed in, people follow their applications everywhere, withdraw them and answer offers
  (`hiring.mine.*`); they see their stage, interviews and offers, never notes, scores or verdicts.
- **Candidates** are a place's own (by email or account, never twice). Staff add them, as from an agency or by
  email, and put them forward for openings. A candidate applies once per opening.
- **Applications** move through the opening's stages with a history of who moved them and why; they end hired,
  rejected (with a reason, kept here) or withdrawn.
- **Interviews** are booked with 1 to 10 interviewers who are told. Each gives a verdict (strong yes to strong no)
  they may change until it is held; others' stay hidden until then. With an opening scorecard and `scoring`, each
  interviewer also scores it alone, and the candidate's score is kept when it is marked held.
- **Offers** (`hiring.offers`): pay, start day, the last day to accept, and terms. One open offer per application;
  sent, it cannot change. A candidate with an account answers it; otherwise staff record their answer. It expires
  after its last day.
- **Hired**, once an offer is accepted. With `employment`, a candidate with an account is taken on in the opening's
  position from the offer's start day, only if the person hiring may hire there (`employment.manage`): hiring
  never gives access the hirer could not give by hand. The opening is filled once enough are hired.
- With `notifications`: the hiring manager hears of applications, interviewers of interviews, and candidates with
  an account of offers, rejections and being hired.
- **Packages** use `siliconie.hiring.interface.api`: `applications_of`.
- **Personal data.** A person's export has their applications, answers, interviews and offers. Erasing them clears
  their details and what they wrote; that an application was made, and how it ended, stays with the place.

## Errors

`no_such_opening`, `no_such_candidate`, `no_such_application`, `no_such_interview`, `no_such_offer`,
`opening_closed`, `opening_draft`, `opening_open`, `opening_on_hold`, `opening_not_open`,
`opening_has_applications`, `already_applied`, `application_closed`, `no_accepted_offer`, `interview_finished`,
`offer_open`, `offer_sent`, `offer_not_sent`, `offer_expired`, `offer_closed`; fields: `no_such_position`,
`invalid_employment_type`, `invalid_headcount`, `hiring_not_a_member`, `pay_range_upside_down`,
`invalid_opening_status`, `closes_in_the_past`, `email_or_phone_needed`, `invalid_email`, `invalid_phone`,
`invalid_pay`, `invalid_currency`, `invalid_stages`, `no_such_stage`, `invalid_interviewers`, `invalid_minutes`,
`invalid_interview_kind`, `invalid_verdict`, `expires_in_the_past`, `criteria_weights_not_100`.
