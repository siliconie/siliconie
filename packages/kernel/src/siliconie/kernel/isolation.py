"""Row-level security: the database's own lock on container data, behind the scoped managers.

Every table of a ``ContainerModel`` gets a policy: a row is visible and writable only when its ``container_id`` is
the container the current transaction works in (set by the pipeline), or when the system actor is acting.
Outside any operation nothing is visible.

A package enables it in a migration:

    from siliconie.kernel.isolation import EnableIsolation

    class Migration(migrations.Migration):
        dependencies = [("notes", "0001_initial")]
        operations = [EnableIsolation("note")]

The database role the application connects with must not be a superuser and must not have BYPASSRLS, or
Postgres skips every policy. The kernel's system checks report both.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator
from uuid import UUID

from django.core import checks
from django.db import connection, connections, transaction
from django.db.migrations.operations.base import Operation
from django.utils import timezone

POLICY = "siliconie_container"

_CONDITION = ("container_id = NULLIF(current_setting('siliconie.container', true), '')::uuid "
              "OR current_setting('siliconie.system', true) = 'on'")


def enable_sql(table: str) -> list[str]:
    t = connection.ops.quote_name(table)
    return [
        f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY {POLICY} ON {t} USING ({_CONDITION}) WITH CHECK ({_CONDITION})",
    ]


def disable_sql(table: str) -> list[str]:
    t = connection.ops.quote_name(table)
    return [
        f"DROP POLICY IF EXISTS {POLICY} ON {t}",
        f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY",
        f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY",
    ]


class EnableIsolation(Operation):
    """A migration operation that puts a container model's table under row-level security."""

    reversible = True
    reduces_to_sql = True

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    def deconstruct(self):
        return "siliconie.kernel.isolation.EnableIsolation", [self.model_name], {}

    def state_forwards(self, app_label, state):
        pass

    def _run(self, app_label, schema_editor, state, statements):
        model = state.apps.get_model(app_label, self.model_name)
        for sql in statements(model._meta.db_table):
            schema_editor.execute(sql)

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        self._run(app_label, schema_editor, to_state, enable_sql)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        self._run(app_label, schema_editor, from_state, disable_sql)

    def describe(self):
        return f"Put {self.model_name} under container row-level security"

    @property
    def migration_name_fragment(self):
        return f"isolate_{self.model_name.lower()}"


@contextmanager
def system_context(container: UUID | None = None) -> Iterator[object]:
    """Act as the system actor, in a transaction, for maintenance code such as a shell or a data migration.
    The system actor sees every container's rows; its work should still go through operations where it can."""
    from .context import Context, bind
    from .contracts import registry
    from .ids import new_id
    from .pipeline import isolate
    from .refs import SYSTEM, SYSTEM_CONTAINER, ContainerRef

    if container is not None:
        ref = registry.one("kernel.container_directory").resolve(container)
        if ref is None:
            raise LookupError(f"no container {container}")
    else:
        ref = ContainerRef(SYSTEM_CONTAINER, "system", (SYSTEM_CONTAINER,), SYSTEM_CONTAINER)
    ctx = Context(actor=SYSTEM, container=ref, request_id=new_id(), now=timezone.now(), channel="system")
    with transaction.atomic(), bind(ctx):
        isolate(ctx)
        yield ctx


def isolated_tables() -> dict[str, tuple[bool, bool, bool]]:
    """For every container model's table that exists: (row security on, forced, the kernel's policy present). A
    table not made yet is left out: its migration has not run, and ``migrate`` must not be stopped from running
    it."""
    from django.apps import apps

    from .data import ContainerModel

    tables = sorted({m._meta.db_table for m in apps.get_models() if issubclass(m, ContainerModel)})
    if not tables:
        return {}
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
            "EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid AND p.polname = %s) "
            "FROM pg_class c WHERE c.relname = ANY(%s) AND c.relkind = 'r' "
            "AND c.relnamespace = to_regnamespace(current_schema())",
            [POLICY, tables])
        found = {name: (rls, forced, policy) for name, rls, forced, policy in cursor.fetchall()}
    return {t: found[t] for t in tables if t in found}


@checks.register(checks.Tags.database)
def check_isolation(app_configs=None, databases=None, **kwargs):
    if not databases or "default" not in databases:
        return []
    errors: list[checks.CheckMessage] = []
    try:
        state = isolated_tables()
    except Exception:  # the table list needs a database; the migrate command reports what is missing
        return []
    for table, (rls, forced, policy) in state.items():
        if not (rls and forced and policy):
            errors.append(checks.Error(
                f"{table} holds container data but is not under row-level security.",
                hint="Add EnableIsolation('<model>') to a migration of its package.",
                id="siliconie.E001"))
    with connections["default"].cursor() as cursor:
        cursor.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
        row = cursor.fetchone()
    if row and row[0]:
        errors.append(checks.Warning(
            "The database role is a superuser or has BYPASSRLS, so Postgres skips row-level security.",
            hint="Connect the application with an ordinary role that owns no bypass rights.",
            id="siliconie.W001"))
    return errors
