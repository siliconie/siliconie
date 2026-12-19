# Credentials

Licences, certificates, insurance and registrations of businesses and people: what they hold, until when, who checked
it, and a reminder before it runs out. The last of the four small packages tenders will be built on; also for drivers,
sellers, schools and staff files.

## What the old code did, and what changes

- The checklist lived in one person's app, and the holder ticked "valid" themself. Here a check is made by somebody
  else, is kept with who, when and where, and is shown only to the holder, the place that made it and places inside
  it. The platform's own checks are shown to everyone a record is shared with.
- A licence counted as expired from the morning of its last day. Here it holds through that day, where the place is.
- It was judged only against today. Here any day can be asked about: a tender asks about its closing day.
- "Expiring soon" was a colour on a screen. Here people are told before, and once it has expired.
- What a tender's due diligence looked at was a free checklist. Here it can ask for kinds, and gets back for each one
  whether it is held on the day, expired or missing, and whether it was checked.

## What it keeps

- **Kind**: a kind of credential, kept by the platform or a place, and usable in every place inside it (the
  platform's, everywhere): who it is about (a place, a person or either), whether it must have an expiry day, a number
  and a file, and when to remind.
  Retired, never deleted.
- **Record**: one credential: kind (or a title of its own), issuer, number, first and last day, a file, a note, and the
  person who looks after it. A place keeps its own and its members'. A person keeps their own at the platform,
  where no staff see them unless they share them.
- **Share**: lets one other place see one record. The holder makes and ends it. One a package made, such as a bid's,
  is seen and ended only through that package, so a tender can keep bidders sealed.
- **Check**: a place's finding that a record is good or not, with a note the holder reads.

## Rules

- Once shared or checked, a record no longer changes: correct it by replacing it, so a check always stands for what was
  looked at. It can then be withdrawn, saying why, but not deleted.
- A renewal replaces the old record. Both count on the days they cover, and reminders about the old one stop.
- Nobody checks what is about them, what they recorded, or what belongs to a place they are a member of.
- Deleting a person's account deletes the records about them, with their files.

## Who does what

`credentials.read` and `credentials.manage` for a place's own records, `credentials.check` for records shared with it,
`credentials.configure` for kinds. Everyone signed in keeps their own (`credentials.mine.*`).

## Later

- Credentials of things, such as a vehicle's insurance; asking an issuer's register directly; asking somebody to share.
- A platform's list of kinds (in Tanzania: business licence, TIN, VAT, tax clearance, CRB, OSHA, WCF, NSSF) belongs in
  the app's setup, not in this package.
