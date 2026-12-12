"""For a package whose things people engage with: plug in a ``TargetType`` for each kind of thing.

    from siliconie.kernel import plugin
    from siliconie.engagement.interface.targets import REACT, REPORT, ReactionRules, Rules, TargetType

    @plugin("thread_message")
    class Messages(TargetType):
        type = "thread.message"

        def place(self, ctx, target_id): ...       # the place it is in, or None when there is no such thing
        def can_see(self, ctx, target_id): ...     # may the person in ctx see it?
        def rules(self, ctx, target_id):           # what may be done with it; the default is all but ratings
            return Rules(actions=frozenset({REACT, REPORT}), reactions=ReactionRules(max_per_person=3))
        def can_moderate(self, ctx, target_id): ...  # its author, the place's managers…
        def about(self, ctx, target_id):           # for notifications
            return {"title": "your message", "link": "/threads/…", "owner": author_id}

Engagement refuses a type nobody plugged in, and a target ``can_see`` does not allow.
"""
from ..application.ports import TargetType
from ..domain.entities import (ACTIONS, BOOKMARK, DEFAULT_ACTIONS, FOLLOW, MENTION, RATE, REACT, REPORT, SHARE,
                               RatingRules, ReactionRules, Rules)

__all__ = ["ACTIONS", "BOOKMARK", "DEFAULT_ACTIONS", "FOLLOW", "MENTION", "RATE", "REACT", "REPORT", "SHARE",
           "RatingRules", "ReactionRules", "Rules", "TargetType"]
