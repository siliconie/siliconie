# siliconie-fundraising

Fundraising campaigns: a church's new roof, a school's desks, a club's trip, a family's medical bill.

- **A campaign** has a title, a story, a goal in a currency and an optional end date. It is for the place's
  **members** or **everyone** signed in with the link. It can set the smallest gift taken online and suggest up to
  six amounts. Drafted, it is **launched** to take gifts, closes on its own at its end date or by hand, and can be
  called off. Once anyone has given, calling off needs `refund`: gifts paid online go back through `payments` at
  once, gifts still on their way go back when they arrive, and gifts recorded by hand are listed for staff to give
  back the way they came (then marked refunded). Givers are told it was called off.
- **Gifts** come online through `payments` (mobile money or card) or are recorded by staff when they came another
  way (cash at a service, a bank transfer, with a reference). A gift counts toward the total once received; failed
  payments never count. Gifts can be refunded, which takes them off the total.
- **The donor wall** names only givers who chose to be named, with their message; the rest show as anonymous.
  Amounts stay private unless the campaign chooses to show them. Staff see every gift with names.
- **Milestones** say what parts of the money go to (iron sheets, 40 desks). When staff mark one spent, saying on
  what, givers are told.
- **Updates** are shown on the campaign and sent to everyone who gave. Givers also hear when their gift arrives and
  when the campaign closes, with the total. Whoever made the campaign hears when the goal is reached.
- **Personal data.** An export lists what someone gave and wrote. Erasing them takes their name and message off the
  wall; the gifts stay as the place's record of money received.

## Errors

`no_such_campaign`, `no_such_gift`, `no_such_milestone`, `campaign_not_draft`, `campaign_not_open`,
`campaign_not_launched`, `campaign_closed`, `campaign_cancelled`, `campaign_has_gifts`, `currency_fixed`,
`milestone_spent`, `gift_not_received`, `refund_failed`, `online_gifts_unavailable`; fields:
`invalid_campaign_status`, `invalid_campaign_visibility`, `invalid_gift_status`, `set_a_goal`, `below_raised`,
`below_minimum`, `end_passed`, `too_many_amounts`, `too_many_milestones`, `invalid_way`, `say_who_gave`,
`invalid_currency`, `out_of_range`.
