# siliconie-credentials

Licences and certificates of places and people: what is held, until when, and who checked it.

- **Kinds** say what a credential needs (expiry day, number, file) and when to remind. They reach every place inside
  the one that keeps them.
- **Records** are kept by a place for itself and its members, and by each person for themself.
- **Sharing** lets another place see a record and **check** it. From then on the record is fixed; renewals replace it.
- **Reminders** go to whoever looks after a record before it expires, and once it has.

Staff use `credentials.kind.*`, `credentials.record.*`, `credentials.shared.*` and `credentials.check.add`; people use
`credentials.mine.*`. Other packages use `siliconie.credentials.interface.api`, for example to ask which of the needed
kinds a bidder holds on a tender's closing day. Files need `siliconie-storage` and a storage provider.
