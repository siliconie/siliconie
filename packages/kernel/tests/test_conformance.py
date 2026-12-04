"""The kernel's own plug-ins and test doubles pass the suites plug-in authors use."""
from django.test import TestCase

from siliconie.kernel import Credentials
from siliconie.kernel.builtins import (DatabaseAuditSink, DatabaseEventBus, DatabaseIdempotencyStore, DjangoCache,
                                       MemoryRateLimiter)
from siliconie.kernel.conformance import (AuditSinkConformance, AuthenticationConformance, AuthorizerConformance,
                                          CacheConformance, ContainerDirectoryConformance, EventBusConformance,
                                          IdempotencyStoreConformance, JobQueueConformance, RateLimiterConformance,
                                          SecretStoreConformance, SigningKeysConformance)
from siliconie.kernel.jobs import DatabaseJobQueue
from siliconie.kernel.testing import GrantAuthorizer, StaticDirectory, TokenAuthentication
from siliconie.kernel.vault import DatabaseSecretStore, DatabaseSigningKeys


class DjangoCacheConforms(CacheConformance, TestCase):
    def make(self):
        return DjangoCache()


class MemoryRateLimiterConforms(RateLimiterConformance, TestCase):
    def make(self):
        return MemoryRateLimiter()


class DatabaseIdempotencyConforms(IdempotencyStoreConformance, TestCase):
    def make(self):
        return DatabaseIdempotencyStore()


class DatabaseAuditSinkConforms(AuditSinkConformance, TestCase):
    def make(self):
        return DatabaseAuditSink()


class DatabaseEventBusConforms(EventBusConformance, TestCase):
    def make(self):
        return DatabaseEventBus()


class DatabaseSecretStoreConforms(SecretStoreConformance, TestCase):
    def make(self):
        return DatabaseSecretStore()


class DatabaseSigningKeysConforms(SigningKeysConformance, TestCase):
    def make(self):
        return DatabaseSigningKeys()


class DatabaseJobQueueConforms(JobQueueConformance, TestCase):
    def make(self):
        return DatabaseJobQueue()


class TokenAuthenticationConforms(AuthenticationConformance, TestCase):
    def make(self):
        return TokenAuthentication()

    def valid(self):
        token, actor = self.subject.issue()
        return Credentials({"authorization": f"Bearer {token}"}), actor.id


class StaticDirectoryConforms(ContainerDirectoryConformance, TestCase):
    def make(self):
        return StaticDirectory()

    def existing(self):
        return self.subject.add("team", parent=self.subject.add(), isolating=False).id


class GrantAuthorizerConforms(AuthorizerConformance, TestCase):
    def make(self):
        return GrantAuthorizer()
