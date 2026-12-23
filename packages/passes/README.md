# siliconie-passes

Passes that let someone in: a code (or the QR made from it) that the holder shows and door staff check. For event
tickets, training sessions, a gym's 10-visit card, a staff badge or a guest list. Packages issue passes for what
they sell or run; a place can also issue them by hand.

- **A pass** has a code of 12 characters, printed as `K7MX-PQ4R-2DHT`. Codes avoid look-alikes (0/O, 1/I/L), so
  they can be read out or typed, and at about 59 bits they can't be guessed. The holder is a person with an
  account, or a name (a walk-in, a plus one).
- **Rules a door applies:** a window (`valid_from`, `valid_until`), the doors it opens (`gates`; none means any) and
  how many times it can be used (1 to 1,000). A pass can be revoked with a reason, and restored.
- **At the door**, staff with `passes.check` (the **door** role, which can do nothing else) type or scan a code. The
  answer says whether to let them in and why not (`already_used`, `revoked`, `too_early`, `expired`, `wrong_gate`,
  `unknown`), names the holder to compare with who stands there, and shows uses left. A code from another place is
  `unknown`. Every scan is kept, let in or not, and a mistaken admission can be undone.
- **Holders** see their passes here with codes (`passes.mine.list`), for an app to show as a QR.
- **Packages** use `siliconie.passes.interface.api`: `issue`, `revoke`, `revoke_all` (for something called off),
  `counts` and `of_subject`. They hear who was let in from the `passes.admitted` event (and `passes.undone`).
- **Personal data.** An export lists the passes someone holds. Erasing them clears the name printed on them; the
  passes stay as the place's record of who came.

## Errors

`no_such_pass`, `no_such_scan`, `pass_revoked`, `pass_not_revoked`, `nothing_to_undo`, `try_again`; fields:
`invalid_pass_status`, `say_who_holds_it`, `no_such_person`, `invalid_uses`, `ends_before_it_starts`,
`too_many_gates`.
