# siliconie-links

Typed links between things of any package: this section *supports* that one, this policy *replaces* the old one, this
lesson *depends on* another. And the map of what is linked to what.

- **Kinds.** Every installation has `related` and `contradicts` (both read the same either way), `supports`, `cites`,
  `replaces` and `depends_on`. The last two may not lead back round to where they started. A package adds its own kind
  with a `Kind` plug-in, and may say which types it joins.
- **Making.** `links.create` links two things the person may see. It stands when they may change the thing it goes
  from. Otherwise it is a **suggestion** that someone who may change it confirms or rejects (`links.decide`).
  `links.remove` takes a link away, and anyone may withdraw their own suggestion.
- **Reading.** `links.list` gives a thing's links both ways, a page at a time. `links.map` gives the things around one
  up to three steps out, at most 500, and the links between them. Nobody sees a link to something they may not see.
- **Across places.** A link belongs to the place of the thing it goes from. It may lead into another place when the
  person may see what is there.

The things are another package's. It plugs in an `End` for each type, saying where a thing is, who may see it, who may
link from it and what it is called:

```python
from siliconie.links.interface.ends import End

@plugin("notes_links")
class Notes(End):
    type = "notes.note"
    def place(self, ctx, thing_id): ...
    def can_see(self, ctx, thing_id): ...
    def can_link(self, ctx, thing_id): ...
```

It declares in its manifest that the type implements `links.end`, and calls `links.forget` when one of its things goes
(`forget_within` when a larger thing goes with all its parts). `siliconie-versions` does this for repositories and their
items. Events: `links.link.made`, `.decided`, `.removed`.

Good to know:

- One thing has at most 1,000 links that stand going from it, and 100 suggestions waiting. A suggestion never keeps
  others from making a link, unless it is the very same one, which they can accept. Accepting checks the rules again, so
  a suggestion that no longer fits can only be rejected. The same link cannot be made twice; for a kind that reads both ways,
  either way round counts as the same.
- Links do not follow branches or revisions: a link joins two items whatever branch one looks at.
- A thing's package answers who may see it each time, so a link to something that went without `forget` is only hidden,
  not removed.
