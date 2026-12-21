# Version control

Structured content with a history: a tree of typed items (a section, an article, a task), saved as revisions, on
branches. Not source code hosting. Products such as ideas, courses, regulations and policies are built on it.

Status: all six built, December 2026: `versions` (0.1.4), `merging` (0.1.1), `proposals` (0.1.1), `forks` (0.1.0),
`links` (0.1.1) and `sharing` (0.1.0). No app has them installed yet.

| Package | What it does | Stands on |
| --- | --- | --- |
| `versions` | Items, revisions, branches, compare, restore, editions (named versions) | kernel; storage for files, if there |
| `merging` | Three-way merge of two branches, field by field; conflicts and settling them | versions |
| `proposals` | Suggest a change, review it, accept all or part, credit who did it | merging; approvals, thread and notifications, if there |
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

## proposals

- A proposal **is** its branch: what is proposed is read, compared, reviewed and merged like any other work. Without a
  branch of their own, a person gets one, which is closed with the proposal.
- `proposals.propose` is enough to save to one's own proposal, so people can help without the right to save elsewhere.
- Taking a part leaves the proposal open with the rest, as `merging` knows what is left. The old engine closed it.
- A review is about the work as the reviewer saw it. It no longer stands when the work changes. Sending it again answers
  what was asked for, so nothing has to be dismissed by hand.
- The old engine counted approvals itself. Here `approvals` does: a place that sets a flow for `proposals.proposal`
  needs its sign-off, for exactly the work that was signed. Where no flow is set, nobody has to sign: the usual flow
  would leave somebody who works alone with nobody to ask.
- Credit goes to everybody who saved work on the branch, the reviewers who said yes, and who accepted. It is history,
  not ownership.
- The author settles conflicts too, by bringing the target's news into the proposal.

## forks

- A copy is a repository of its own, with new item ids and a list of which item here is which one there. The old engine
  only made the copy; taking updates and sending back are new.
- A protected branch inside the copy holds the original as last fetched, under the copy's ids. So an update is an
  ordinary merge: conflicts, taking a part and settling all come from `merging`.
- Sending back starts a branch in the original from the newest revision the two have in common, puts the copy's tree on
  it, and opens an ordinary proposal. Changes that were accepted as they were sent count as common from then on, fetched
  or not. An update fetched but not taken in does not, so sending never undoes it.
- The person crosses to the other place as themselves. The offer is what lets them; one that is not offered looks like
  one that does not exist.
- Files are copied once each way, into the place that will hold them.
- Licences are checked against everything the copy stands on, also through copies of copies. Inside one place no licence
  is needed.

## links

- The old engine linked items of one repository only. Here a link joins any two things a package vouches for (an
  `End` plug-in, as engagement's targets and thread's subjects), in one place or two: an item and a whole document, a
  course's lesson and a policy.
- Kinds are plug-ins, as the old profiles' link kinds were: words both ways, reading the same both ways or not, the
  types each end may be, the same type only. `replaces` and `depends_on` may not come back round.
- Suggesting stays: a person who may see the thing but not change it suggests, and someone who may change it decides.
- The old map was worked out on reading, and only from what the reader may see. So is this one, up to three steps and
  500 things.
- Links do not follow branches. Keeping them in revisions would mean merging and copying them for little gain.
- A suggestion holds nothing back: circles, room and duplicates the other way round count only links that stand, and
  accepting checks again. Links of a kind that may not come round are made one at a time, under a lock.
- Mentions written as `[[Title]]` in a body are not links yet; they may become suggestions later.

## sharing

- The old engine's share links worked only for repositories marked unlisted, and let holders read or comment. Here a
  link is to any one thing a package vouches for (a `Subject` plug-in), and gives reading only: commenting needs to know
  who somebody is, so it stays with people who are in the place.
- Kept from it: the token is shown once and only its hash is stored, a label, an end, taking back, the last opening.
  New: a link always ends (30 days unless said, a year at most), may ask people to sign in, and counts its openings.
- A document's link shows the whole document or one item with everything under it, on the main branch, another branch or
  one fixed revision. It never shows history, people or the item's surroundings.
- Holders ask in the app's own place; the token alone says where the thing is.

## Rules

- At most 5,000 items, 12 levels, 500 changes a save, 200,000 characters a body, 200 open branches.
- One save at a time per repository: it holds the repository's row.
- A text compare looks at the part that differs. When that is very large, it is shown as replaced as a whole.
