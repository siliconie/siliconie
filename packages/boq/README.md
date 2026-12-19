# siliconie-boq

Bills of quantities: priced lists of work or goods, for tenders, contracts, quotations and purchase orders.

- A **bill** has sections and items (a unit, a quantity, a rate, specs such as "grade at least 25"). It changes
  freely until it is **frozen** into a version.
- A **version** never changes. Offers and measurements stand on one; line ids are kept from version to version, and
  `boq.version.changes` says what is different between two.
- An **offer** is someone's rates against a version. It says whether it is complete, offers are compared line by
  line with their specs checked, and a negotiated price is a new revision.
- A **measurement** says how much of each line is done to date, and what that is worth.

Staff use `boq.bill.*`, `boq.line.*`, `boq.version.*` and `boq.measurement.*`. Offers have no operations: the package
that owns the bid or quotation uses `siliconie.boq.interface.api` and decides who sees them.
