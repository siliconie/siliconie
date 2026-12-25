# siliconie-assays

What a sample was found to hold: gold 12.4 g/t, moisture 11 %, aflatoxin 2 ppb. For miners, traders, farmers'
co-operatives, food processors, water boards.

- **An assay** is about something kept on the platform (a lot from `lots`, or anything a package plugs in as a
  `Subject`) or something named by hand, with its results (a name, a value and a unit each), the sample's
  reference and dates, and notes.
- **Honest sources:** `declared` is the holder's own statement; `lab` needs the lab's name and its report attached
  (a storage file), and says only that: the platform hasn't checked it.
- **Checked:** someone other than whoever recorded it, with **Checks assays**, marks it checked against the report
  or a sample of their own; whoever recorded it is told. Nobody checks their own.
- **Never edited:** a wrong assay is withdrawn with a reason and recorded again.
- **On a lot,** an assay is added to the lot's sealed history as "tested", so a public trace shows it.
- `assays.latest` gives each result's newest value for something, from the assays still standing.

Roles: **Records assays**, **Checks assays**; owners and managers do both.
