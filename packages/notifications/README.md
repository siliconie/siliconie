# siliconie-notifications

Notifications for Siliconie: every person has an inbox, open apps see new notifications as they arrive, and each
notification is sent on through the providers installed (phone push, email, SMS, chat apps…), as its sender asks
and as the person allows.

Notifications sends nothing itself. **Providers** are separate packages, such as `siliconie-firebase-push` and
`siliconie-smtp-mail`, or an SMS company's own package; notifications finds every one installed, offers the
channels they serve, routes each channel through them, and keeps what became of every message.

## What it offers

- **An inbox per person**, across every place they belong to: newest first, unread counts, read and unread, read
  all.
- **Live updates** without a socket: `notifications.inbox.wait` answers as soon as something new arrives, or after
  up to 25 seconds. Calling it in a loop keeps an app live through the same JSON endpoint and sign-in as every
  other call.
- **Channels from providers.** A channel exists when a provider serves it. Phone push goes to each person's app
  installs, one per phone, the one for its own app first; installs the provider has forgotten are dropped. Email
  and SMS go to the person's proved addresses, when the sender asks for them.
- **Routing with fallback.** The setting `notifications.routes` says which providers send each channel, in the
  order they are tried, such as `{"sms": ["bong_sms", "other_sms"]}`; a place may set its own, and use its own
  provider accounts. A channel left out is sent by every provider serving it, in the order they are installed.
  When one fails, the next is tried; when all fail, the job tries again later.
- **Delivery receipts.** A provider that takes its service's delivery reports gets them at
  `/api/v1/hooks/notifications.<provider>`, and each notification records whether its message was delivered.
- **One set of providers for everything.** The kernel's own messages (sign-in codes, account warnings) go out
  through the same providers.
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
| `notifications.broadcast.preview` | platform staff: how many people a broadcast reaches (everyone signed up, members of places, chosen people), and how many have an email address, a phone or the app |
| `notifications.broadcast.send` | platform staff: send it, in the background in parts of a thousand; refused if the count changed since the preview (`expected`). It may also go to `emails` and `phones` typed by hand, which need not belong to anyone here: each is sent once, by email or text message as chosen, with no inbox and no app link; a phone typed without its country takes the setting `notifications.calling_code` |
| `notifications.provider.list`, `.test` | platform staff: the providers, and a test through one |

## Writing a provider

A provider is a package with a plug-in of `notifications.provider`. It depends on notifications, never the other
way round:

```python
from siliconie.kernel import plugin
from siliconie.notifications.interface.providers import NotSetUp, Outgoing, Provider, Receipt, Sent

@plugin("bong_sms")
class BongSms(Provider):
    channel = "sms"          # or "email", "push", "whatsapp"…
    label = "Bong SMS"
    regions = ("TZ", "KE")
    receipts = True

    def ready(self, ctx):    # credentials here? ctx is in the place the message comes from
        return bool(ctx.secret(ctx.settings("bong_sms.api_key")))

    def send(self, ctx, to, message: Outgoing) -> Sent:
        ...                  # send message.text to the number `to`
        return Sent(provider_id=answer["id"])

    def receive(self, ctx, incoming):   # a delivery report: check it is really from the service first
        ...
        return [Receipt(provider_id=report["id"], delivered=report["status"] == "DELIVERED")]
```

List the class in the package's manifest `plugins`, with the settings and secrets it reads. `send` raises
`NotSetUp` without credentials, `AddressGone` for an address that will never work, and anything else to have the
next provider tried. Platform staff see every provider, whether it is set up, and send a test through it with
`notifications.provider.list` and `notifications.provider.test`.

## In development

Choose the log provider, which writes every message to the log:

```python
SILICONIE = {"plugins": {"notifications.provider": ["smtp_mail", "log"]}}
```
