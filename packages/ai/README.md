# siliconie-ai

AI help any package can offer: write, summarise, translate, rewrite and classify. AI is off until a place switches
it on, reads nothing until the person agrees, and changes nothing until the person applies what it wrote.

- **Providers plug in**, like payment providers: `claude`, `gemini` and `openai` (ChatGPT) are packages of their
  own, each with its own key (a place's, or the platform's). ai asks them in the order of the setting
  `ai.providers` (a place may set its own), skipping any without a key and moving on when one is down.
- **A place decides** (`ai.setup`): `ai.enabled` switches it on, `ai.tasks` chooses the tasks, and limits cap
  requests per person per hour (`ai.person_hourly`, 20) and per place per month (`ai.place_monthly`, 2,000).
- **A person agrees first** (`ai.consent.give`) and can take it back. Without it nothing is sent anywhere.
- **Asking** (`ai.ask`, or `siliconie.ai.interface.api.ask` from another package) frames the person's text as
  material, never instructions, so text saying "ignore the above" is only text. The answer is kept as a draft
  labelled "Made with AI" with the provider, model and tokens used. A draft changes nothing: the person applies
  it (`ai.draft.apply`), and then it is theirs, or discards it. Refusals and failures are kept too.
- **Staff** see which providers are ready, the month's usage by provider, and who asked for what and how it
  went, never the text or the answer.
- **Personal data:** export lists agreements and drafts; erasing takes back agreements and blanks what was asked
  and written, keeping counts.

- **Reading pictures** (task `read`, from another package): up to five JPEG, PNG, WebP or GIF pictures of 5 MB each
  go to the provider with the instruction, such as reading the marks on a scanned script. Only the answer is kept,
  never the pictures.

Packages give `api.ask` only text the person may read; ai does not check what it is given.

## Errors

`people_only`, `no_consent`, `ai_off_here`, `task_not_allowed`, `consent_needed`, `ai_hourly_limit`,
`monthly_limit_reached`, `no_such_draft`, `draft_not_ready`; fields: `invalid_task`, `invalid_labels`.
