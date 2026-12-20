# siliconie-proposals

Suggest a change to a `siliconie-versions` repository, review it, and take it in, whole or in part, with credit.

- **A proposal is a branch.** Start one with `proposals.create`, save to it with `proposals.save`, and send it with
  `proposals.send`. `proposals.propose` is enough for that: helping needs no right to save to the repository itself.
- **Reviews.** `good`, or `changes` with what should change, which sends it back. A review stands only for the work the
  reviewer saw. Nobody reviews work they had a part in.
- **Accepting.** `proposals.preview` shows what it would do and what both sides changed; `proposals.accept` takes all of
  it or only some items. The rest stays open, or is turned down with a reason (`finish`).
- **Catching up.** The author brings the target's news into the proposal and settles conflicts there
  (`proposals.behind`, `proposals.catch_up`).
- **Credit.** `proposals.credit.list` says who wrote, reviewed and accepted each revision that came from a proposal.

It works with these where they are installed:

- **approvals**: a place that sets a flow for `proposals.proposal` needs its sign-off before accepting. Changing the work
  afterwards needs a new one. A no sends the proposal back. Without a flow of its own, a place needs no sign-off.
- **thread**: people talk about a proposal in its thread (subject `proposals.proposal`), once it was sent.
- **notifications**: those who can accept hear of new proposals, and the author how theirs went.

```python
from siliconie.proposals.interface import api as proposals

made = proposals.create(ctx, repo_id, "Clearer safety rules")
```

Packages that manage their own kind of repository use this API, check who may see and accept, and listen to
`proposals.proposal.changed` to tell people. The operations, notices and lists here leave such repositories out.
