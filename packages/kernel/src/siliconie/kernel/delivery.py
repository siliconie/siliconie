"""Outbound delivery: messages sent to a person through a channel such as email or SMS, from a template.

    # in a package's manifest
    templates=[Template("notes.shared", subject="{{ who }} shared a note", body="Open it: {{ link }}",
                        translations={"sw": ("{{ who }} ameshiriki dokezo", "Lifungue: {{ link }}")})]

    # in a handler
    delivery.send(ctx, Address("email", "asha@example.com"), "notes.shared", {"who": "Juma", "link": url})

An email also goes out as HTML, in the place's look (the ``kernel.email.*`` settings: a name, a colour, a
logo and a footer), with the plain text beside it for mail apps that show only text. A template may name a
button: ``action`` is its words and ``link`` its address, both templates; the button shows only when the link
renders to an https address.

A message is rendered when it is sent, in the context's language. Ordinary messages go out through a job, so a
slow or failing channel never holds up the request and is retried. A message that carries a code or a link
that signs someone in is sent with ``sensitive=True``: it goes out after the transaction commits and is never
stored anywhere.
"""
from __future__ import annotations

import html as _html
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
    action: str = ""  # an email's button: its words, a template
    link: str = ""  # the button's address, a template (such as "{{ link }}")
    action_translations: Mapping[str, str] = field(default_factory=dict)  # locale -> the button's words


@dataclass(frozen=True)
class Brand:
    """How a place's emails look: the ``kernel.email.*`` settings."""

    name: str = ""
    color: str = "#0F766E"
    on_color: str = "#FFFFFF"
    logo: str = ""  # an https address of an image
    footer: str = ""


@dataclass(frozen=True)
class Message:
    channel: str
    to: str
    subject: str
    body: str
    container: Any = None  # the container it is sent from, so a router can choose that place's provider
    html: str = ""  # an email's HTML, beside the plain ``body``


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

        send_mail(message.subject, message.body, None, [message.to], fail_silently=False,
                  html_message=message.html or None)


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


_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_URL = re.compile(r"(https://[^\s<>\"']+)")


def brand_of(ctx: Any) -> Brand:
    """The look of emails sent from the context's place; the defaults where a setting is unset or not valid. A
    place that names no look of its own (a business standing on its own root) takes the platform's."""
    from . import registry
    from .settings import resolve

    where: Any = None  # the context's own place, until it turns out to have no look of its own

    def get(key: str) -> str:
        try:
            value = ctx.settings(f"kernel.email.{key}") if where is None else resolve(f"kernel.email.{key}", where)
        except Exception:  # an install without the kernel's settings (some tests)
            return ""
        return value if isinstance(value, str) else ""

    if not get("brand"):
        try:
            platform = registry.one("kernel.container_directory").platform()
        except Exception:  # no directory here (some tests)
            platform = None
        if platform is not None and getattr(ctx.container, "id", None) != platform.id:
            where = platform

    base = Brand()
    color, on_color, logo = get("color"), get("on_color"), get("logo")
    return Brand(name=get("brand"), color=color if _COLOR.match(color) else base.color,
                 on_color=on_color if _COLOR.match(on_color) else base.on_color,
                 logo=logo if logo.startswith("https://") else "", footer=get("footer"))


def _paragraphs(text: str) -> str:
    """Plain text as HTML paragraphs: escaped, lines kept, https addresses made links."""
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        if not block.strip():
            continue
        safe = _html.escape(block.strip()).replace("\n", "<br>")
        safe = _URL.sub(lambda m: f'<a href="{m.group(1)}" style="color:inherit;word-break:break-all">'
                                  f'{m.group(1)}</a>', safe)
        out.append(f'<p style="margin:0 0 16px;font-size:16px;line-height:1.55;color:#1F2937">{safe}</p>')
    return "".join(out)


def layout(brand: Brand, subject: str, body: str, action: str = "", link: str = "") -> str:
    """An email's HTML: the place's name or logo on top, the subject as the heading, the text, an optional
    button, and the footer. Tables and inline styles only, as mail apps need."""
    e = _html.escape
    head = (f'<img src="{e(brand.logo)}" alt="{e(brand.name)}" height="40" style="display:block;height:40px">'
            if brand.logo else
            f'<span style="font-size:20px;font-weight:700;color:{brand.color}">{e(brand.name)}</span>'
            if brand.name else "")
    button = ""
    if action and link.startswith("https://"):
        button = (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 24px">'
                  f'<tr><td style="border-radius:12px;background:{brand.color}">'
                  f'<a href="{e(link)}" style="display:inline-block;padding:14px 28px;font-size:16px;'
                  f'font-weight:600;color:{brand.on_color};text-decoration:none;border-radius:12px">{e(action)}</a>'
                  f'</td></tr></table>'
                  f'<p style="margin:0 0 16px;font-size:13px;line-height:1.5;color:#6B7280">'
                  f'Or open this address: <a href="{e(link)}" style="color:#6B7280;word-break:break-all">'
                  f'{e(link)}</a></p>')
    footer = e(brand.footer) if brand.footer else e(brand.name)
    return ('<!DOCTYPE html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
            '<body style="margin:0;padding:0;background:#F3F4F6;font-family:-apple-system,Segoe UI,Roboto,'
            'Helvetica,Arial,sans-serif">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F3F4F6">'
            '<tr><td align="center" style="padding:32px 16px">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="max-width:560px;background:#FFFFFF;border-radius:20px;overflow:hidden">'
            f'<tr><td style="height:6px;background:{brand.color}"></td></tr>'
            '<tr><td style="padding:28px 32px 8px">'
            f'{head}</td></tr>'
            '<tr><td style="padding:8px 32px 16px">'
            f'<h1 style="margin:0 0 16px;font-size:22px;line-height:1.3;color:#111827">{e(subject)}</h1>'
            f'{_paragraphs(body)}{button}</td></tr></table>'
            f'<p style="margin:16px 0 0;font-size:12px;color:#9CA3AF">{footer}</p>'
            '</td></tr></table></body></html>')


def render_email(template_name: str, data: Mapping[str, Any], locale: str = "en",
                 brand: Brand | None = None) -> tuple[str, str, str]:
    """A template as an email: its subject, its plain text, and its HTML in the brand's look."""
    from django.template import Context, Engine

    subject, body = render(template_name, data, locale)
    t = templates.get(template_name)
    action = t.action_translations.get(locale) or t.action_translations.get(locale.split("-")[0]) or t.action
    engine = Engine(autoescape=False)
    ctx = Context(dict(data))
    action = " ".join(engine.from_string(action).render(ctx).split()) if action else ""
    link = engine.from_string(t.link).render(ctx).strip() if t.link else ""
    return subject, body, layout(brand or Brand(), subject, body, action, link)


def channel_for(name: str) -> DeliveryChannel:
    active = registry.active("kernel.delivery")
    for impl in sorted(active, key=lambda i: not i.preferred):  # stable: routers first, then in order
        if name in impl.channels or "*" in impl.channels:
            return impl
    raise ConfigurationError(f"no active delivery plug-in serves the channel {name!r}")


def send(ctx: Any, to: Address, template: str, data: Mapping[str, Any] | None = None, *,
         sensitive: bool = False) -> None:
    from django.db import transaction

    html = ""
    if to.channel == "email":
        subject, body, html = render_email(template, data or {}, ctx.locale, brand_of(ctx))
    else:
        subject, body = render(template, data or {}, ctx.locale)
    message = Message(to.channel, to.to, subject, body, container=ctx.container.id, html=html)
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
                  {"channel": message.channel, "to": message.to, "subject": subject, "body": body, "html": html},
                  container=ctx.container.id)
