# siliconie-forks

Copy a `siliconie-versions` repository, in the same place or another, keep where it came from, take updates from the
original and send changes back.

- **Offering.** `forks.offer.set` says who outside the place may copy a repository (`nobody`, `readers`, `everyone`),
  under which licence, how to name the authors, and whether changes are welcome back. People of the place may always copy
  it there. Nothing is offered until somebody says so.
- **Copying.** `forks.copy` makes a repository with the same items and files, a history of its own, and the titles,
  licences and authors of everything it stands on. Only what is or was on the original's main branch can be copied.
- **Updates.** `forks.news` shows what the original got. `forks.fetch` brings it in on a branch of its own, beside the
  copy's work; `forks.preview` and `forks.update` merge it, all or some items, with conflicts settled as in `merging`.
- **Sending back.** `forks.changes` shows what the copy has that the original did not get. `forks.send` makes it a
  proposal in the original's place, in the sender's name, for all changes or some items. Sending again while it waits
  replaces it. `forks.sent.list` says how it went, without naming who reviewed it there.

Licences are short summaries to apply and explain, not legal advice. A copy made from another place keeps to them: work
under a share-alike licence, or the owner's own terms, keeps it, and non-commercial work stays so.

```python
from siliconie.forks.interface import api as forks

made = forks.copy(ctx, original_id, title="Our own handbook")
```

`ctx` is the person's, in the place of the copy. Packages that manage their own kind of repository use this API; the
operations here leave such repositories out. The event is `forks.fork.made`.

Good to know:

- A copy is its place's own. When the offer ends or the original is removed, it stays, without updates. Erasing a text in
  the original does not erase it in copies made before.
- At most 100 files are copied at once, and the limits of the place they go to apply. If a copy fails halfway, the bytes
  already written stay with the storage provider without a record.
