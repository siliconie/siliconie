# siliconie-engagement

What people do with things on Siliconie, whatever those things are: react, rate and review, bookmark, follow,
share, mention and report. Engagement never knows what a thing is. A **target** is a type, such as
`thread.message`, and an id; the package that owns the type plugs in and says who may see each target, what may be
done with it, and who moderates it.

Comments are not engagement: a discussion under something is a thread about it, in the thread package, so there
is one way to talk on the platform.

## What it offers

- **Reactions.** Emoji or stickers. Pressing a reaction adds it, pressing it again takes it away, and with one
  reaction each (the default) pressing another switches to it. A target may allow several each, only some emoji,
  no stickers, or reactions that cannot be changed.
- **Ratings and reviews.** Off unless the target's owner turns them on. One rating each, on the owner's scale
  (1 to 5 unless changed), with an optional written review and, when the owner names them, parts rated on the same
  scale (`RatingRules(criteria=("taste", "service"))`); changing it replaces it. Average, spread and each part's
  average are kept. The target's moderators can reply (the person who rated is told) and hide an unfair rating
  with a reason: a hidden rating is not shown to others or counted, and stays hidden if it is changed.
- **Bookmarks** in named collections, **follows** (the target's package tells followers what is new), and
  **shares**, to another target the person may see (such as a thread) or outside the platform.
- **Mentions.** The target's package says who is mentioned, as sent and as edited, and decides who may be (in a
  thread, its participants). Only people newly mentioned are told.
- **Reports.** One open report each per target, with a reason (`other` needs details). A target's own moderators
  (as its owner says: its author, the place's managers) decide its reports; the platform's moderators decide any.
  A report goes `open` → `under_review` → `resolved` or `dismissed`, and a closed report stays closed; the
  reporter is told. Taking the target down is its own package's business.
- **Counts kept per target**, in the same transaction as each change, so a page of targets reads in one query.
- **Reading.** The state of up to 100 targets at once (counts, what the person did, ratings, what they may do),
  one target's summary, who reacted, reviews, a person's own activity and bookmark collections, and the most
  engaged targets of a type. Targets the person may no longer see drop out of their lists.
- **Sticker packs.** The platform's packs, kept at the root, are everyone's; a place's packs are for what happens in
  it and in the places inside it. A sticker's picture is a file in storage, kept for `engagement.sticker`.
- **Notifications** of type `engagement.*`, so people can mute them: a target's owner when others react, rate or
  share; a person when mentioned; a reporter when their report is decided.
- **Personal data.** A person's export lists what they did; erasing it takes it out of every target's counts.

## Plugging in a target type

```python
from siliconie.kernel import plugin
from siliconie.engagement.interface.targets import REACT, REPORT, ReactionRules, Rules, TargetType

@plugin("thread_message")
class Messages(TargetType):
    type = "thread.message"

    def place(self, ctx, target_id): ...         # the place it is in, or None when there is no such thing
    def can_see(self, ctx, target_id): ...       # may the person in ctx see it?
    def visible(self, ctx, target_ids): ...      # optional: answer for a page in one query
    def rules(self, ctx, target_id):             # the default allows everything but ratings
        return Rules(actions=frozenset({REACT, REPORT}), reactions=ReactionRules(max_per_person=3))
    def can_moderate(self, ctx, target_id): ...  # its author, the place's managers…
    def about(self, ctx, target_id):             # for notifications
        return {"title": "your message", "link": "/threads/…", "owner": author_id}
```

Engagement refuses a type nobody plugged in and a target `can_see` does not allow: a target nobody vouches for is
never shown. Other packages use `siliconie.engagement.interface.api`: `mention`, `state`, `followers`, `forget`
(once a target is deleted for good), and sticker checks and links.

## Operations

| Operation | Who |
|---|---|
| `engagement.react`, `.rate`, `.unrate`, `.bookmark`, `.unbookmark`, `.follow`, `.unfollow`, `.share`, `.report` | everyone signed in, on what they may see |
| `engagement.state`, `.summary`, `.reactions`, `.reviews`, `.mine`, `.collections`, `.top`, `.stickers`, `.report.mine` | everyone signed in |
| `engagement.report.of_target`, `.report.decide` | a target's moderators, and the platform's |
| `engagement.pack.list`, `.pack.create`, `.pack.update`, `.sticker.upload`, `.sticker.add`, `.sticker.remove` | a place's owners for its packs; the platform's sticker curators for everyone's |
| `engagement.report.list` | the platform's moderators |
