# siliconie-sharing

Private links. Whoever holds one sees one thing, such as a document or a section of it, until the link ends or is taken
back. They need no account and no place in the business.

- **Making.** `sharing.create` makes a link to a thing the person may share, and answers its `token` and `url` once.
  Only a hash is kept, so a lost link is replaced, not looked up. A link always ends: after 30 days unless its maker
  says, and at most after a year, or sooner where the place sets `sharing.most_days`.
- **Looking after.** `sharing.list` shows a thing's links to those who may share it, `sharing.mine` one's own, and
  `sharing.place.list` all of a place's to its managers: who each is for (`note`), how often and when it was last
  opened. `sharing.change` moves the end, and `sharing.revoke` or `sharing.place.revoke` stops a link at once.
- **Opening.** `sharing.open` answers what the holder sees, `sharing.read` more parts of a large thing, `sharing.file`
  a file in it. With `sign_in`, only people who are signed in can open it. A link gives reading, nothing else.

The things are another package's. It plugs in a `Subject` for each type (`siliconie.sharing.interface.subjects`), saying
where a thing is, who may share it, and what a stranger with a link sees. It declares in its manifest that the type
implements `sharing.subject`, and calls `sharing.forget` or `forget_within` when things go. `siliconie-versions` does
this for documents and their items. Events: `sharing.share.made`, `.revoked`; neither carries the token.

Good to know:

- The token comes after `#` in the address, which browsers do not send to servers. The page reads it and calls
  `sharing.open` in the app's own place; it should not put it anywhere else.
- A link keeps working when the person who made it leaves. Managers see it in `sharing.place.list`.
- A link stops while its place is closed, turned sharing off, or is not licensed for it.
- One thing has at most 50 working links. Who opened a link is not kept, only how often.
- Sharing with a named person is not this package's job: give them a role in the place.
