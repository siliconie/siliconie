"""Identity's manifest: the root wiring that brings its four layers together."""
from siliconie.kernel import (PLATFORM, Bool, Choice, Duration, Manifest, Many, Number, PersonalData, Role,
                              Settings, Template, Text, registry)

from . import __version__
from .messages import FIELD_MESSAGES, MESSAGES
from .application.authenticators import PLUGINS as AUTHENTICATORS, Authenticator
from .application.events import ALL as EVENTS
from .application.notices import KINDS as NOTICES, LISTENERS
from .application.oidc import OidcClient
from .application.passwords import BreachedPasswords
from .application.personal import erase_person, export_person
from .application.ports import PasswordHasher, Store
from .application.security import check_two_step
from .application.sessions import PLUGINS as ACTORS
from .domain.rules import LOCK_CHOICES, STAY_CHOICES
from .application.settings_types import ByAudience, OidcProviders
from .infrastructure.hasher import Argon2Hasher
from .infrastructure.hibp import PwnedPasswordsRange
from .infrastructure.oidc import HttpOidcClient
from .infrastructure.store import DjangoStore
from .interface.account import OPERATIONS as ACCOUNT
from .interface.admin import OPERATIONS as ADMIN
from .interface.signin import OPERATIONS as SIGN_IN


def _methods(factor: str):
    def choices():
        return [name for name, cls in registry.plugins("identity.authenticator").items() if factor in cls.factors]
    return choices


HOUR, DAY = 3600, 86400

settings = Settings("identity", [
    Many("methods.first", default=["password", "email_code"], choices=_methods("first"),
         label="Ways to sign in"),
    Many("methods.second", default=["totp", "email_code", "recovery_code"], choices=_methods("second"),
         label="Second factors"),
    Choice("methods.default", default="password", choices=_methods("first"), label="Default way to sign in"),
    Text("totp.issuer", default="Siliconie", max_length=60, scope=PLATFORM,
         label="The name authenticator apps show for this platform"),
    Bool("signup.open", default=False, label="Anyone can sign up here"),
    Bool("signup.verify", default=True,
         label="New people prove their email or phone with a code to sign up (if not, it stays unverified)"),
    OidcProviders("oidc.providers", default=[], scope=PLATFORM, label="OpenID Connect providers to sign in with"),
    # Each person's own security choices, within what the interfaces need (see application/security.py).
    Choice("two_step", default="enrolled", choices=["enrolled", "on", "off"], personal=True, check=check_two_step,
           label="Two-step sign-in: always, never, or when an authenticator app is linked"),
    Choice("lock", default="now", choices=list(LOCK_CHOICES), personal=True,
           label="When the app locks after it is left"),
    Choice("stay", default="platform", choices=["platform", *STAY_CHOICES], personal=True,
           label="How long a sign-in lasts (platform: the session lifetime)"),
    Bool("two_step_asked", default=False, personal=True,
         label="The person was asked once whether to turn two-step sign-in on"),
    ByAudience("assurance.minimum", default={"platform": 2, "manage": 1, "member": 1}, minimum=1, maximum=2,
               label="Factors needed, by audience"),
    ByAudience("session.lifetime", kind="duration", default={"platform": 12 * HOUR, "manage": 30 * DAY,
                                                             "member": 30 * DAY},
               minimum=300, maximum=365 * DAY, label="Session lifetime, by audience"),
    ByAudience("session.idle", kind="duration", default={"platform": HOUR, "manage": 7 * DAY, "member": 7 * DAY},
               minimum=300, maximum=365 * DAY, label="Idle time before a session ends, by audience"),
    Number("password.min_length", default=12, minimum=8, maximum=128, scope=PLATFORM),
    Bool("password.check_breached", default=True, scope=PLATFORM, label="Refuse passwords known from breaches"),
    Duration("code.lifetime", default="10m", minimum="1m", maximum="1h", scope=PLATFORM),
    Number("code.attempts", default=5, minimum=1, maximum=20, scope=PLATFORM),
    Duration("personal_token.max_lifetime", default="90d", minimum="1d", maximum="365d", scope=PLATFORM),
    Many("notices", default=list(NOTICES), choices=NOTICES, scope=PLATFORM,
         label="Security notices people are sent"),
])

ME = ["identity.me.read", "identity.me.update", "identity.me.factors", "identity.me.sessions", "identity.me.close",
      "identity.me.tokens", "identity.session.step_up", "identity.session.end"]
ANONYMOUS = ["identity.sign_in", "identity.sign_up", "identity.recovery"]
PEOPLE = ["identity.person.read", "identity.person.manage", "identity.person.lock", "identity.person.sessions",
          "identity.person.factors"]

LINKS = {"source": "https://github.com/siliconie/siliconie", "issues": "https://github.com/siliconie/siliconie/issues"}

manifest = Manifest(
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    name="identity",
    summary="People, how they sign in, and how they prove it.",
    tier="core",
    categories=["foundation.identity"],
    tags=["authentication", "sessions", "mfa", "oidc", "api-keys"],
    links=LINKS,
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "actor": ">=0.1.3,<0.2"},
    contracts=[Store, PasswordHasher, Authenticator, BreachedPasswords, OidcClient],
    plugins=[DjangoStore, Argon2Hasher, *AUTHENTICATORS, PwnedPasswordsRange, HttpOidcClient, *ACTORS],
    commands=[*SIGN_IN, *ACCOUNT, *ADMIN],
    events=EVENTS,
    listeners=LISTENERS,
    permissions=[*ANONYMOUS, *ME, *PEOPLE],
    settings=settings,
    roles=[
        Role("member", "member", ME, label="Member"),
        Role("super_admin", "platform", PEOPLE, label="Super administrator"),
        Role("support", "platform", ["identity.person.read", "identity.person.sessions"], label="Support"),
    ],
    personal_data=[PersonalData("identity.person", export_person, erase_person,
                                "Profile, identifiers, sign-in methods and sessions")],
    templates=[
        Template("identity.code", subject="Your code: {{ code }}",
                 body="Your code is {{ code }}. It expires in a few minutes. If you did not ask for it, ignore this "
                      "message.",
                 translations={"sw": ("Nambari yako: {{ code }}",
                                      "Nambari yako ni {{ code }}. Itaisha muda wake baada ya dakika chache. Kama "
                                      "hukuiomba, puuza ujumbe huu.")}),
        Template("identity.already_registered", subject="You already have an account",
                 body="Someone tried to sign up with this address, which already has an account. To get in, sign in "
                      "or recover your account. If this was not you, ignore this message.",
                 translations={"sw": ("Tayari una akaunti",
                                      "Mtu amejaribu kujisajili kwa anwani hii, ambayo tayari ina akaunti. Ili "
                                      "kuingia, ingia au rejesha akaunti yako. Kama si wewe, puuza ujumbe huu.")}),
        Template("identity.invite", subject="You are invited",
                 body="Sign in with this address and the code {{ code }}. It expires in {{ minutes }} minutes.",
                 translations={"sw": ("Umealikwa",
                                      "Ingia kwa anwani hii na nambari {{ code }}. Itaisha muda baada ya dakika "
                                      "{{ minutes }}.")}),
        Template("identity.welcome", subject="An account was made for you",
                 body="Hello {{ name }}. An account was made for you with this address. To sign in, enter this "
                      "address and ask for a code to be sent here.",
                 translations={"sw": ("Akaunti imeundwa kwa ajili yako",
                                      "Habari {{ name }}. Akaunti imeundwa kwa ajili yako kwa anwani hii. Ili "
                                      "kuingia, weka anwani hii na uombe nambari itumwe hapa.")}),
        Template("identity.notice.new_device", subject="New sign-in to your account",
                 body="Your account was signed in to from {{ device }} at {{ address }} on {{ when }}. If this was "
                      "you, there is nothing to do. If not, change your password and end your other sessions.",
                 translations={"sw": ("Kuingia kupya kwenye akaunti yako",
                                      "Akaunti yako imeingiwa kutoka {{ device }} kwenye {{ address }} tarehe "
                                      "{{ when }}. Kama ni wewe, hakuna la kufanya. Kama si wewe, badilisha "
                                      "nenosiri lako na umalize vipindi vingine.")}),
        Template("identity.notice.credentials", subject="How you sign in has changed",
                 body="On {{ when }} your sign-in method \"{{ method }}\" was changed ({{ change }}). If this was "
                      "not you, recover your account now.",
                 translations={"sw": ("Njia yako ya kuingia imebadilika",
                                      "Tarehe {{ when }} njia yako ya kuingia \"{{ method }}\" ilibadilishwa "
                                      "({{ change }}). Kama si wewe, rejesha akaunti yako sasa.")}),
        Template("identity.notice.password_reset", subject="Your password was reset",
                 body="On {{ when }} staff removed your password. Sign in with a code "
                      "sent to this address, then set a new password under You, Security. If you did not ask "
                      "for this, reply to this email.",
                 translations={"sw": ("Nenosiri lako limewekwa upya",
                                      "Tarehe {{ when }} wafanyakazi waliondoa nenosiri lako kwa ombi lako. Ingia "
                                      "kwa msimbo unaotumwa kwenye anwani hii, kisha weka nenosiri jipya kwenye "
                                      "Wewe, Usalama. Kama hukuomba hili, jibu barua pepe hii.")}),
        Template("identity.notice.identifier", subject="An address was added to your account",
                 body="On {{ when }} a new {{ kind }} was added to your account. If this was not you, recover your "
                      "account now.",
                 translations={"sw": ("Anwani imeongezwa kwenye akaunti yako",
                                      "Tarehe {{ when }} {{ kind }} mpya iliongezwa kwenye akaunti yako. Kama si "
                                      "wewe, rejesha akaunti yako sasa.")}),
        Template("identity.notice.token", subject="An access token was made",
                 body="On {{ when }} an access token was made for your account. If this was not you, revoke it and "
                      "recover your account now.",
                 translations={"sw": ("Tokeni ya ufikiaji imeundwa",
                                      "Tarehe {{ when }} tokeni ya ufikiaji iliundwa kwa akaunti yako. Kama si "
                                      "wewe, ifute na urejeshe akaunti yako sasa.")}),
    ],
)
