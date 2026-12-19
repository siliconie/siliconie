# siliconie-approvals

Who approves what, in which order, in any place. Nobody approves their own work.

- A **flow** says the steps for one kind of thing: roles or people, how many must agree, and from what amount.
- A **request** is one thing waiting. It keeps the steps it was asked under, and what was asked: approving something
  that changed since is refused.
- A **decision** is one person's answer, with a note.

Staff use `approvals.flow.*` and `approvals.request.*`. A package that has something to approve declares that its type
implements `approvals.subject`, plugs in a `Subject` for it, and asks with `siliconie.approvals.interface.api`:

    class Awards(Subject):
        type = "tender.award"
        label = "Tender awards"

        def describe(self, ctx, subject_id):
            award = ...
            return About(title=award.title, amount=award.total, currency="TZS", involved=(award.prepared_by,),
                         fingerprint=fingerprint(award.bid, award.total))

        def approved(self, ctx, subject_id, request):
            ...  # in the approval's own transaction; an error leaves the request waiting

    approvals.ask(ctx, "tender.award", award.id, note="Lowest complete bid")
