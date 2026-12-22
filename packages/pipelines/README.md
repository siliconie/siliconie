# siliconie-pipelines

Boards of stages that cards move through, with amounts and odds: sales deals, leads, job applicants, a purchase or
tender process. A card can be about any record another package keeps, such as a contact.

- **Pipelines** belong to a place and have a currency for their amounts. Start one from a template (`sales`,
  `leads`, `hiring`) or give its stages. Staff with `pipelines.configure` set them up; `pipelines.manage` adds and
  moves cards; `pipelines.read` sees them.
- **Stages** are in order; each is `open`, or a last one where cards are `won` or `lost`. A stage has default
  `odds` (won 100, lost 0) and may mark cards `stale` after `stale_days` in it. Stages can be added anywhere,
  renamed, reordered, and taken away once their cards are moved to another stage of the same kind. A stage with
  cards keeps its kind, and a pipeline keeps at least one open stage.
- **Cards**: a title, an `amount`, odds of their own (else the stage's), a day expected to close, the member who
  looks after them (told where `notifications` is installed), where they came from (`source`), a note, and what
  they are **about**: a record whose package plugs in a `pipelines.subject` (see
  `siliconie.pipelines.interface.subjects`); `contacts` does for `contact`. A card starts at the top of the first
  open stage, or the one given.
- **Moving.** `pipelines.card.move` puts a card in another stage or another place in its stage (below `after`).
  Into a lost stage keeps why; out of a won or lost one opens it again. Every move is kept and shown with the card.
- **Promoting.** `pipelines.card.promote` wins a card in its pipeline and starts one in another about the same
  record: a lead becomes a deal, an applicant is onboarded. Each points at the other, and the old one no longer
  moves.
- **Seeing it:** `pipelines.board.show` (each stage with its cards, top first), `pipelines.card.list` (by stage,
  status, owner, the caller's own, record or title; or, without a pipeline, every card about a record), and
  `pipelines.pipeline.summary` (per stage: cards, amount, weighted amount, stale; open totals, won and lost).
- **With activities.** Where `activities` is installed, calls and meetings can be about a card (type `card`).
- **Packages** use `siliconie.pipelines.interface.api`: `of_subject`, and `move_subject` when a record becomes
  another (contacts calls it when two are merged).
- **Personal data.** A person's export has the cards they made or look after. Erasing them takes their name out;
  the place keeps its cards and their history.

## Errors

`no_such_pipeline`, `no_such_stage`, `no_such_card`, `pipeline_archived`, `pipeline_has_amounts`,
`pipeline_has_no_won_stage`, `stage_has_cards`, `needs_an_open_stage`, `card_promoted`; fields: `invalid_currency`,
`invalid_stage_kind`, `invalid_odds`, `invalid_card_amount`, `invalid_date`, `stage_names_repeat`,
`no_such_template`, `no_such_open_stage`, `move_cards_first`, `promote_to_another`, `card_not_a_member`,
`unknown_subject_type`, `no_such_subject`.
