"""Outbound delivery: messages sent to a person through a channel such as email or SMS, from a template.

    # in a package's manifest
    templates=[Template("notes.shared", subject="{{ who }} shared a note", body="Open it: {{ link }}",
                        translations={"sw": ("{{ who }} ameshiriki dokezo", "Lifungue: {{ link }}")})]

    # in a handler
    delivery.send(ctx, Address("email", "asha@example.com"), "notes.shared", {"who": "Juma", "link": url})

A message is rendered when it is sent, in the context's language. Ordinary messages go out through a job, so a
slow or failing channel never holds up the request and is retried. A message that carries a code or a link
that signs someone in is sent with ``sensitive=True``: it goes out after the transaction commits and is never
stored anywhere.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, ClassVar, Mapping

from .contracts import Contract, Mode, contract, plugin, registry
from .errors import ConfigurationError, Invalid

log = logging.getLogger("siliconie.delivery")

_CHECKS = {
    "email": re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$"),
    "sms": re.compile(r"^\+[1-9][0-9]{6,14}$"),
}


@dataclass(frozen=True)
class Address:
    channel: str
    to: str

    def __post_init__(self) -> None:
        check = _CHECKS.get(self.channel)
        if check is not None and not check.match(self.to):
            raise Invalid(fields={"to": f"{self.channel}_address_expected"})


@dataclass(frozen=True)
class Template:
    name: str
    subject: str
    body: str
    translations: Mapping[str, tuple[str, str]] = field(default_factory=dict)  # locale -> (subject, body)


@dataclass(frozen=True)
class Message:
    channel: str
    to: str
    subject: str
    body: str
    container: Any = None  # the container it is sent from, so a router can choose that place's provider


@contract
class DeliveryChannel(Contract):
    """Sends a rendered message. Implementations name the channels they serve; the first active one that serves
    a message's channel sends it. Raise on failure, so the job retries."""

    name = "kernel.delivery"
    mode = Mode.FIRST
    channels: ClassVar[frozenset[str]] = frozenset()  # "*" serves every channel
    # A router (such as the notifications package, which hands messages to the providers installed) is asked
    # before the plain channels, for the channels it serves.
    preferred: ClassVar[bool] = False

    def send(self, message: Message) -> None:
        raise NotImplementedError

    def send_in(self, ctx: Any, message: Message) -> None:
        """Send with the context it is sent in. Routers override this; plain channels only need ``send``."""
        self.send(message)


@plugin("django_email")
class DjangoEmail(DeliveryChannel):
    """Email through Django's email backend (EMAIL_BACKEND, EMAIL_HOST and DEFAULT_FROM_EMAIL)."""

    channels = frozenset({"email"})

    def send(self, message: Message) -> None:
        from django.core.mail import send_mail

        send_mail(message.subject, message.body, None, [message.to], fail_silently=False)


@plugin("console", opt_in=True)
class Console(DeliveryChannel):
    """Writes every message to the log instead of sending it. For development; active only when chosen in
    SILICONIE['plugins']['kernel.delivery']."""

    channels = frozenset({"*"})

    def send(self, message: Message) -> None:
        log.info("delivery to %s by %s: %s", message.to, message.channel, message.subject)


class Templates:
    def __init__(self) -> None:
        self._by_name: dict[str, Template] = {}

    def declare(self, template: Template) -> None:
        known = self._by_name.get(template.name)
        if known is not None and known != template:
            raise ConfigurationError(f"two templates are named {template.name!r}")
        self._by_name[template.name] = template

    def get(self, name: str) -> Template:
        try:
            return self._by_name[name]
        except KeyError:
            raise ConfigurationError(f"no installed package declares the template {name!r}") from None


templates = Templates()


def render(template_name: str, data: Mapping[str, Any], locale: str = "en") -> tuple[str, str]:
    from django.template import Context, Engine

    t = templates.get(template_name)
    subject, body = t.translations.get(locale) or t.translations.get(locale.split("-")[0]) or (t.subject, t.body)
    engine = Engine(autoescape=False)
    ctx = Context(dict(data))
    subject = " ".join(engine.from_string(subject).render(ctx).split())
    return subject, engine.from_string(body).render(ctx)


def channel_for(name: str) -> DeliveryChannel:
    active = registry.active("kernel.delivery")
    for impl in sorted(active, key=lambda i: not i.preferred):  # stable: routers first, then in order
        if name in impl.channels or "*" in impl.channels:
            return impl
    raise ConfigurationError(f"no active delivery plug-in serves the channel {name!r}")


def send(ctx: Any, to: Address, template: str, data: Mapping[str, Any] | None = None, *,
         sensitive: bool = False) -> None:
    from django.db import transaction

    subject, body = render(template, data or {}, ctx.locale)
    message = Message(to.channel, to.to, subject, body, container=ctx.container.id)
    channel = channel_for(to.channel)  # refuse now, not later, when nothing serves the channel
    if sensitive:
        def go() -> None:
            try:
                channel.send_in(ctx, message)
            except Exception as exc:  # never logged with the message: it holds a code
                log.warning("a sensitive message to a %s address was not sent: %s", to.channel, type(exc).__name__)
        transaction.on_commit(go)
        return
    from . import jobs

    jobs.schedule("kernel.delivery.dispatch",
                  {"channel": message.channel, "to": message.to, "subject": subject, "body": body},
                  container=ctx.container.id)
