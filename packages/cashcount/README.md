# siliconie-cashcount

Counting cash collected (a Sunday offering, a shop's day, a gate's tickets) with a second pair of eyes.

- **A count sheet** has lines: what each part is for (a giving fund, say), how it came (cash, cheque, mobile money)
  and either its amount or the notes and coins counted (`{"10000": 3, "500": 4}`), which must add up.
- **The counter** drafts and changes it, then submits it. **Other people sign it off** (`cashcount.signoffs`, two by
  default, at most three): never the counter, and no one twice. Anyone who may sign can send it back with a reason;
  it returns to the counter as a draft, its sign-offs gone, and the counter is told.
- **Only when signed off does it post:** each line goes where it belongs, through a `Destination` another package
  plugs in (`siliconie.cashcount.interface.destinations`). With `giving` installed, a line to a giving fund becomes an
  anonymous gift with its receipt. Voiding a signed-off sheet takes back what it posted.
- Sheets are numbered `CS-2026-0001` per place.

Roles: **Counts cash** drafts and submits; **Signs counts off** signs or sends back; owners and managers also void
sheets and set how many sign-offs they need.
