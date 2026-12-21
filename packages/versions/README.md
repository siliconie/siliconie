# siliconie-versions

Structured content with a history, for anything people write together and need to look back on: policies, courses,
regulations, plans, ideas.

- A **repository** holds a tree of **items** (sections, lessons, articles). Each has a title, a body and typed fields.
- A **save** is a list of changes, kept as one numbered **revision** or not at all. If somebody saved since you opened
  it, yours is refused rather than written over theirs.
- A **branch** is a line of work of its own. A protected branch takes saves from managers only.
- **Compare** two revisions: which items were added, edited, moved or removed, and which lines of a body changed.
- **Restore** one item, or everything, as it was. Nothing in between is lost.
- An **edition** names a revision, such as "2026 edition", for good.
- A manager can **erase** one text from the whole history, such as a password typed by mistake.

A package adds a kind of repository with a type that extends `versions.repository` and a `Kind` plug-in: see
`siliconie.versions.interface.api`. Versions brings one kind itself, `versions.document`. Files in fields need
`siliconie-storage`; the rest needs only the kernel.

Where `siliconie-links` is installed, repositories (`versions.repository`) and their items (`versions.item`, by the
item's id) can be linked to each other and to other things: "supports", "replaces" and the like. Seeing one takes
`versions.read`, linking from it `versions.write`. Repositories whose own package manages them are left out. When a
repository is removed, its links and its items' links go too.

Where `siliconie-sharing` is installed, those with `versions.manage` can make a private link to a repository or to one
item with everything under it. The holder reads titles, bodies, fields and files, and sees no history, branches or people.
The option `at` names a branch to follow or a revision to stay with; without it the link follows the main branch.

Merging branches is the job of `siliconie-merging`: see `spec/plans/version-control.md`.
