# siliconie-notifications

Notifications for Siliconie: every person has an inbox, open apps see new notifications as they arrive, and each
notification is sent on by phone push, email or SMS, as its sender asks and as the person allows.

## What it offers

- **An inbox per person**, across every place they belong to: newest first, unread counts, read and unread, read
  all.
- **Live updates** without a socket: `notifications.inbox.wait` answers as soon as something new arrives, or after
  up to 25 seconds. Calling it in a loop keeps an app live through the same JSON endpoint and sign-in as every
  other call.
- **Phone push** through Firebase Cloud Messaging, to Android, iOS and web apps. Each app install registers its
  token; a notification goes to one install per phone, the one for its own app first. Installs Firebase has
  forgotten are dropped.
- **Email and SMS** through the kernel's delivery, to the person's verified addresses, when the sender asks.
- **People's choices**: turn push, email or SMS off for all notifications, for a type
  (`form.response.submitted`) or for the types that start with a name (`form`). The most specific choice counts;
  the inbox always keeps everything.
- **Later**: a notification can wait until a set time.
- **Each channel is its own job**, so a failing one is retried alone, and each notification records what became of
  every channel (sent, muted, no address, no device, not set up).
- **Personal data**: what was sent to a person, their devices and their choices are exported and erased with the
  kernel's personal-data operations, and forgotten when an account closes.

## Sending from a package

```python
from siliconie.notifications.interface import api as notifications

notifications.notify(ctx, [person_id], "form.response.submitted", "A new answer to Customer survey",
                     body="Juma answered it.", link=f"/forms/{form.id}/answers")
```

Types start with your package's name. Push is sent by default; ask for `channels=["push", "email"]` to email as
well. `at` sends later; `app` names the app that opens it, for push.

## Operations

| Operation | Who |
| --- | --- |
| `notifications.inbox.list`, `.count`, `.wait`, `.read`, `.read_all` | everyone signed in, about themselves |
| `notifications.preference.list`, `.set`, `.clear` | everyone signed in, about themselves |
| `notifications.device.register`, `.unregister`, `.list` | everyone signed in, about themselves |
| `notifications.send` | owners and managers of a place, to its members |
| `notifications.platform.send` | platform staff, to anyone or every member of a place |

## Setting up phone push

Make a Firebase project, download a service account key (JSON) from its settings, and store the whole file as the
platform secret `notifications/firebase`. To use another secret, change the setting `notifications.push.firebase`.
Until then pushes are recorded as not set up. In development, choose the log instead:

```python
SILICONIE = {"plugins": {"notifications.push": ["log"]}}
```
