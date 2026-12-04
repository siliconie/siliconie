"""Identity's tables, in Django. The application never sees them: ``store.py`` maps them to the domain's
records.

People, identifiers, credentials, challenges, sessions, service accounts and API keys are
platform-wide: authentication happens before the container is known, and one person spans many containers. They
are reached only through identity's operations and plug-ins. Service accounts and API keys carry the container
they belong to, and identity's authorizer keeps them inside it.

Nothing here holds a secret in readable form: passwords and recovery codes are hashed, codes and tokens are keyed
hashes, and authenticator-app secrets are sealed by the kernel vault.
"""
from django.db import models

from siliconie.kernel.ids import new_id

from ..domain.entities import ACTIVE


class Person(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    status = models.CharField(max_length=10, default=ACTIVE)
    display_name = models.CharField(max_length=200, blank=True)
    locale = models.CharField(max_length=20, default="en")
    time_zone = models.CharField(max_length=60, default="UTC")
    avatar_file_id = models.UUIDField(null=True)
    created_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "identity_person"


class RepresentedActor(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    kind = models.CharField(max_length=40)
    represents = models.CharField(max_length=64)
    display_name = models.CharField(max_length=200)
    avatar_file_id = models.UUIDField(null=True)
    status = models.CharField(max_length=10, default=ACTIVE)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "identity_represented_actor"
        constraints = [models.UniqueConstraint(fields=["kind", "represents"], name="identity_represented_once")]


class Handle(models.Model):
    """Handles of people and represented actors, kept in one table so they share one namespace."""

    value = models.CharField(max_length=30, primary_key=True)
    owner_kind = models.CharField(max_length=20)
    owner_id = models.UUIDField()
    created_at = models.DateTimeField()

    class Meta:
        db_table = "identity_handle"
        constraints = [models.UniqueConstraint(fields=["owner_kind", "owner_id"], name="identity_handle_owner")]


class Identifier(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="identifiers")
    kind = models.CharField(max_length=10)  # email or phone
    value = models.CharField(max_length=320, unique=True)  # normalised
    verified_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "identity_identifier"


class Credential(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="credentials")
    method = models.CharField(max_length=40)
    data = models.JSONField(default=dict)  # a hash, a sealed secret, or a list of hashes; never a readable secret
    confirmed = models.BooleanField(default=True)
    created_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "identity_credential"
        constraints = [models.UniqueConstraint(fields=["person", "method"], name="identity_credential_method")]


class Link(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="links")
    issuer = models.CharField(max_length=255)
    subject = models.CharField(max_length=255)
    provider = models.CharField(max_length=40)
    created_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "identity_link"
        constraints = [models.UniqueConstraint(fields=["issuer", "subject"], name="identity_link_subject")]


class Challenge(models.Model):
    """A sign-in, sign-up, verification, recovery or step-up in progress."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    purpose = models.CharField(max_length=20)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, null=True)
    identifier = models.ForeignKey(Identifier, on_delete=models.CASCADE, null=True)
    session = models.ForeignKey("Session", on_delete=models.CASCADE, null=True)
    method = models.CharField(max_length=40)
    code_hash = models.CharField(max_length=64, blank=True)
    proved = models.JSONField(default=list)  # the methods proved so far
    audience = models.CharField(max_length=30, blank=True)
    data = models.JSONField(default=dict)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "identity_challenge"


class Session(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="sessions")
    token_hash = models.CharField(max_length=64, unique=True)
    audience = models.CharField(max_length=30, blank=True)
    assurance = models.PositiveSmallIntegerField(default=1)
    methods = models.JSONField(default=list)
    device = models.CharField(max_length=200, blank=True)
    address = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField()
    last_seen_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    idle_seconds = models.PositiveIntegerField()
    ended_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "identity_session"


class ServiceAccount(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=200)
    created_by = models.UUIDField(null=True)
    created_at = models.DateTimeField()
    disabled_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "identity_service_account"


class ApiKey(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    service_account = models.ForeignKey(ServiceAccount, on_delete=models.CASCADE, related_name="keys")
    prefix = models.CharField(max_length=20)
    key_hash = models.CharField(max_length=64, unique=True)
    label = models.CharField(max_length=200, blank=True)
    created_by = models.UUIDField(null=True)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    last_used_at = models.DateTimeField(null=True)
    scopes = models.JSONField(default=list)

    class Meta:
        db_table = "identity_api_key"


class PersonalToken(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="tokens")
    prefix = models.CharField(max_length=20)
    key_hash = models.CharField(max_length=64, unique=True)
    label = models.CharField(max_length=200, blank=True)
    scopes = models.JSONField(default=list)
    container_id = models.UUIDField(null=True)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    last_used_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "identity_personal_token"
