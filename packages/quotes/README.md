# siliconie-quotes

Prices worked out for one buyer: for a supplier, a builder, a caterer, a printer, any trade.

- **Asking:** anyone signed in asks a place for a price (`quotes.ask`): what, how much, by when, how to reach them.
  They see what they asked anywhere (`quotes.requests`) and can withdraw it.
- **Quoting:** the place answers a request, or quotes someone unasked, with a draft: priced lines, the currency, a
  deposit percent, terms and the last day it can be accepted. Sending it (`quotes.quote.send`) tells the buyer; a
  sent quote doesn't change, so a new price is a new quote. Quotes are numbered Q-2026-0001 per place.
- **Answering:** the buyer accepts or declines (`quotes.accept`, `quotes.decline`) until the last day; after it, the
  quote runs out. Accepting bills the deposit now and the rest some days later (`quotes.balance_days`) through
  billing, paid online with any provider or recorded by the place; once both are paid, the quote is paid.
  `quotes.quote.accepted` lets other packages fulfil it.
- **Withdrawing:** the place takes back a draft or a sent quote; an accepted one is cancelled, its unpaid invoices
  called off and what was paid sent back where the provider can, else noted to give back by hand.
- **Notifications:** the buyer hears of quotes sent, paid, withdrawn or cancelled; whoever wrote a quote hears it
  was accepted, declined, paid, or ran out.

Roles: **Writes quotes**, with owners and managers; everyone signed in may ask and answer.
