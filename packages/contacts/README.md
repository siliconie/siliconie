# siliconie-contacts

The people and organisations a place deals with, whether or not they use the platform: customers, suppliers and
their clerks, candidates, parents, partners. An address book that any package can name its people from: CRM deals
and cases, hiring, billing, a school's parents.

- **Contacts** belong to one place, and only its staff see them (`contacts.read`, `contacts.manage`). A contact is
  a **person** (with a job title, and maybe the **organisation** they work for, kept here too) or an
  **organisation**. Up to 5 email addresses and 5 phone numbers each, an address, a website, up to 20 tags, a note,
  and the member who looks after them (the **owner**).
- **Phone numbers** are kept one way: +255712345678. One typed without its country, such as 0712 345 678, takes the
  place's setting `contacts.calling_code` (255 for Tanzania); with none set, it is refused.
- **An account.** A person contact may be linked to their account on the platform, once per place.
- **Finding.** `contacts.contact.list` finds by part of a name, email address, phone number or tag, by kind, tag,
  organisation or owner. `contacts.tag.list` counts the tags in use.
- **Duplicates.** Adding a contact answers with others here that share an email address, a phone number, the
  account or the exact name; `contacts.contact.show` lists them too. `contacts.contact.merge` puts two that are one
  together: the second's addresses, tags and people come to the first, and the second is archived and points at the
  first (`merged_into`) from then on. Other packages hear `contacts.contact.merged` and move what they keep.
- **With activities, cases and pipelines.** Where they are installed, calls, meetings, tasks, cases and pipeline
  cards (deals, leads) can be about a contact (type `contact`), and merging two moves those of the one merged away
  to the one kept.
- **Archived, never deleted**, so what other packages kept about a contact still reads.
- **Packages** use `siliconie.contacts.interface.api`: `ensure` finds the contact with an email address, phone
  number or account, or keeps a new one; `summaries` names contacts; `in_place` says whether a place keeps one.
- **Personal data.** A person's export has the contacts linked to their account. Erasing their account unlinks
  them; each place keeps its own record of dealing with them.

## Errors

`no_such_contact`, `contact_archived`, `contact_merged`, `contact_same`, `contact_kinds_differ`,
`contact_person_linked`; fields: `invalid_contact_kind`, `invalid_email`, `invalid_phone`, `invalid_tag`,
`invalid_website`, `only_people_work_for_one`, `no_such_organisation`, `owner_not_a_member`, `too_many`, `too_long`.
