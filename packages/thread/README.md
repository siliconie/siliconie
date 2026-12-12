# siliconie-thread

Conversations on Siliconie. A thread lives in a place and is one of three kinds:

- **direct**: two people; one thread per pair in a place.
- **group**: people with roles (admin, moderator, member); its admins change it and who is in it. A broadcast group
  hears only its admins; an archived one takes no new messages.
- **subject**: about something another package owns, such as a build request or a form answer. That package plugs
  in a `Subject` and says who takes part (the person who asked, staff who review it), who moderates, and who is in
  it from the start; it can post notes, such as "Staff sent it back". This replaces comments under things: one way
  to talk on the platform.

## What it offers

- **Numbered messages.** Each message has its number in its thread. Apps page by number (`before`, or `after` to
  catch up), mark read up to a number, and show how far each person has read. Sending again with the same
  `client_id` keeps one message.
- **What a message holds:** text, attachments (with text or alone), or one sticker; a reply to any message of the
  thread; a forwarded copy; something shared through engagement; or a note from the thread's subject.
- **Attachments** are files in storage, kept for `thread.attachment` in the thread's place: pictures and video
  (with their size), voice notes (with their length and a waveform to draw) and documents. Only the sender's own
  finished uploads are sent, each once; links work for fifteen minutes and only for people in the thread. A
  forwarded copy shares the file, which stays until no message uses it.
- **Editing, deleting, pinning and forwarding.** Senders edit their text. Deleting is for everyone: the message
  keeps its place, saying it was deleted; its text, files and reactions go. A group's moderators delete anyone's
  messages and pin; a subject's moderators as its package says.
- **Engagement.** Messages are `thread.message` targets: people react (emoji or stickers), report, bookmark and
  share them, and mentions (only of people in the thread) are recorded and told through engagement. Threads are
  `thread.thread` targets, so things can be shared into them, which posts them.
- **Your threads** most recently active first, with their last message and unread count; muting, being told of
  every message, mentions only or nothing; clearing a thread for yourself; searching your messages.
- **Live updates without a socket.** `thread.wait` answers as soon as one of your threads changes, or after up to
  25 seconds, with who is typing in the thread you watch. Call it in a loop.
- **Notifications** of type `thread.message` to everyone in the thread but the sender, as they chose.
- **Personal data.** A person's export lists their messages and threads; erasing empties and deletes every message
  they sent and takes them out of every thread.

## For other packages

```python
from siliconie.kernel import plugin
from siliconie.thread.interface.subjects import Subject

@plugin("build_request")
class BuildRequests(Subject):
    type = "container.build"
    def place(self, ctx, subject_id): ...
    def can_take_part(self, ctx, subject_id): ...
    def can_moderate(self, ctx, subject_id): ...
    def people(self, ctx, subject_id): ...
    def title(self, ctx, subject_id): ...
```

Build requests are plugged in already (`container.build`): each step of a review is posted as a note, and what
the person who took it wrote as their message.

`siliconie.thread.interface.api` posts notes in a subject's thread (`note`) and finds it (`of_subject`).

## Operations

Everyone signed in (`thread.use`), on threads they take part in: `thread.direct.open`, `thread.people`, `thread.group.create`,
`thread.subject.open`, `thread.list`, `thread.show`, `thread.update`, `thread.archive`, `thread.participant.add`,
`.remove`, `.role`, `thread.leave`, `thread.settings`, `thread.read`, `thread.clear`, `thread.typing`,
`thread.wait`, `thread.messages`, `thread.message.send`, `.edit`, `.delete`, `.pin`, `.forward`, `thread.pinned`,
`thread.search`, `thread.receipts`, `thread.attachment.upload`, `.finish`, `.link`.
