# Version control

Structured content with a history: a tree of typed items (a section, an article, a task), saved as revisions, on
branches. Not source code hosting. Products such as ideas, courses, regulations and policies are built on it.

Status: `versions` (0.1.1) and `merging` (0.1.0) built, December 2026. The rest is proposed, in this order.

| Package | What it does | Stands on |
| --- | --- | --- |
| `versions` | Items, revisions, branches, compare, restore, editions (named versions) | kernel; storage for files, if there |
| `merging` | Three-way merge of two branches, field by field; conflicts and settling them | versions |
| `proposals` | Suggest a change, review it, accept all or part, credit who did it | merging, approvals, thread |
| `forks` | Copy with its origin and licence; take updates from the original, send changes back | merging, proposals |
| `links` | Typed links between things ("supports", "replaces") and the map of them | kernel |
| `sharing` | Private links to one thing, with an end date | kernel |

Discussion is `thread`'s, stars and follows `engagement`'s, roles `authority`'s, finding things `surfacing`'s. Reports
and appeals will be a package of their own, as the market and chats need them too.

## What the old engine did, and what changes

The old code is `sysc-packages/packages/repository` and, before it, `services.halasoftware.com/capabilities/core/git`.

- Every revision kept the whole tree: about 600 KB a save for 5,000 items. Here a revision keeps what differs from a
  **snapshot**, and a new snapshot is made when that grows past about the square root of the tree. Any revision is read
  from two rows.
- A position was a number from 0, so putting one item first changed all its siblings. Here places have gaps, so it
  changes one.
- History and merging read every revision of the repository. Here a branch's history is found from the branch numbers,
  a page at a time.
- Field values were text only. Here a kind declares typed fields, and files are kept through `storage`.
- Products registered a profile and then imported the engine's internals. Here a kind is a **type** that extends
  `versions.repository`, with a plug-in of `versions.kind`, and products use `interface.api` only.
- Saving could leave out what the person had been looking at. Here the operation always needs it, so nobody overwrites
  what they have not seen.
- Nothing could be taken out of history. Here a manager can erase one text for good (a password, a private detail):
  the revisions stay, and say it was erased.
- Hiding single items inside a shared tree is gone: it complicated every read, merge and copy. Private parts go in
  a repository of their own.
- An item's status and tags are ordinary fields now, so they compare and merge like the others.

## versions

- **Repository**: a kind, a title, a main branch. Archived, then removed.
- **Item**: an id and a type that last through every edit and move. What it says is **content**: title, body, fields.
  Saving the same content again keeps the same content id, also from two branches.
- **Revision**: numbered within the repository; author, message, what changed, and the tree.
- **Branch**: a name and its latest revision. Starts from any revision. A protected branch takes saves from managers
  only. Closing one keeps its history.
- **Edition**: a name for a revision, such as "2026 edition". It never moves.
- **Save**: a list of changes (add, update, move, remove, restore), all or none. `seen` is the revision the person was
  looking at; when the branch has moved on since, the save is refused.
- **Managed kinds**: a kind with `managed = True` is hidden from the place's general operations. Its own package
  decides who may do what, and calls the API.

## merging

- The **base** is found by walking back from both heads, a run of revisions at a time. When two branches took each other
  in, there are several newest common revisions; they are merged first, quietly, to make one base.
- A merge is one revision on the target with two parents: `parent` is the target's head before, `merged` the source's.
- The old engine treated an item as one thing. Here its title, each field, its body, its place and its removal are
  settled on their own, and bodies merge line by line.
- The old engine marked everything behind the source as merged even when only a part was taken, so the rest was lost
  silently. Here a partial merge has no second parent. What was taken is kept as (revision, source revision, items), and
  the next merge counts those items as already settled.
- Looking and merging take the same choices, and merging needs both heads the person looked at.
- A kind's rules are checked on the merged result by `versions`, as for any other save.

## Rules

- At most 5,000 items, 12 levels, 500 changes a save, 200,000 characters a body, 200 open branches.
- One save at a time per repository: it holds the repository's row.
- A text compare looks at the part that differs. When that is very large, it is shown as replaced as a whole.
