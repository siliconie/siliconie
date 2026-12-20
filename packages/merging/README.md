# siliconie-merging

Brings one branch of a `siliconie-versions` repository into another, and lets people settle what both changed.

- **Part by part.** An item's title, each of its fields, its body, its place and its removal merge on their own. Bodies
  merge line by line (a paragraph is a line), and lists of values by what was added and taken out.
- **Conflicts are told, not guessed.** Only a part both branches changed differently is a conflict. It is settled with
  `target`, `source`, `old`, `both` (bodies) or words of your own. Nothing is merged while one is open.
- **Look first.** `merging.preview` shows what would change, and `merging.item.show` what one item would say. Both take
  the same choices as `merging.merge`, and save nothing.
- **Some now, the rest later.** `items` takes only the changes to some items, with whatever they cannot do without
  (`also`). What was taken is written down, so the next merge offers exactly what is left.
- **One revision.** A merge is one new revision on the target, made under the repository's lock. It is refused when
  either branch moved on since the person looked.

Merged text passes the same checks as any other save: the kind's rules, what may go under what, files and limits.

```python
from siliconie.merging.interface import api as merging

found = merging.preview(ctx, repo_id, branch_id)                 # into the main branch
made = merging.merge(ctx, repo_id, branch_id, source_seen=found["source"]["head"],
                     target_seen=found["target"]["head"],
                     settled=[{"item": item_id, "part": "title", "take": "source"}])
```

Emits `merging.branch.merged`. The branch stays open: a package that proposes changes closes it when it wants to.

When items of the same parent were moved around and only some of those moves are taken, the rest may put them in a
slightly different order than the branch had. What the items are, say and belong to is always exact.
