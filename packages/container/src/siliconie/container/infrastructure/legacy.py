"""Import from the old platform's ``container`` schema, keeping every id.

| Old                                              | New                         | Notes                                   |
| ------------------------------------------------ | --------------------------- | --------------------------------------- |
| container.container_kind                         | container_kind              | parent by code; default policy -> settings |
| container.container                              | container_container         | path rebuilt from parent ids; draft -> suspended |
| container.container_policy                       | kernel setting values       | limits, invitations, default role       |
| container.membership                             | container_membership        | roles stay for authority's importer; pending skipped |
| container.invitation                             | container_invitation        | the code is kept as its digest, so old links work |
| public.container_join_requests                   | container_join_request      |                                         |
| public.provisioning_container_templates          | container_template          | policy -> settings; capabilities -> entitlements; required form or plan -> requirements |
| public.provisioning_container_template_children  | container_template_child    |                                         |

Old transfers are not imported: they stay in the old database as history. The old database is only read, in a
read-only transaction. Every run reads the old tables whole and updates rows by id, so it can run again."""
from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from django.db import DEFAULT_DB_ALIAS, connections, transaction
from django.db.utils import ProgrammingError
from django.utils import timezone

from siliconie.kernel.isolation import system_context

from siliconie.identity.interface import api as identity

from ..application.kinds import clean_settings
from ..application.ports import digest, store
from ..domain import rules
from ..domain.errors import Rejected
from . import models as m

OLD = '"container"."{}"'
CONTAINER_STATUS = {"draft": "suspended", "active": "active", "suspended": "suspended", "archived": "archived"}
MEMBER_STATUS = {"active": "active", "suspended": "suspended", "archived": "removed", "left": "left"}
INVITATION_STATUS = {"pending", "accepted", "declined", "expired", "cancelled"}
REQUEST_STATUS = {"pending", "approved", "rejected"}


class Skip(Exception):
    """A row that cannot come across, and why."""


@dataclass
class Report:
    counts: dict[str, int] = field(default_factory=dict)
    skipped: list[tuple[str, str, str]] = field(default_factory=list)  # (step, old id, reason)
    missing: list[str] = field(default_factory=list)  # old tables that were not there

    def lines(self) -> list[str]:
        out = [f"{step}: {n}" for step, n in self.counts.items()]
        out += [f"missing table: {t}" for t in self.missing]
        out += [f"skipped {step} {rid}: {why}" for step, rid, why in self.skipped]
        return out


def _id(v: Any) -> UUID | None:
    return None if v in (None, "") else UUID(str(v))


def _json(v: Any) -> Any:
    """A jsonb value: the raw cursor gives it as text."""
    return json.loads(v) if isinstance(v, str) else v


def _policy_settings(r: dict[str, Any]) -> dict[str, Any]:
    """The old policy columns (or default_policy keys) as container settings."""
    values: dict[str, Any] = {}
    if r.get("maximum_depth") is not None:
        values["container.depth.max"] = int(r["maximum_depth"])
    if r.get("maximum_children") is not None:
        values["container.children.max"] = int(r["maximum_children"])
    if r.get("allowed_child_kinds"):
        values["container.children.kinds"] = list(r["allowed_child_kinds"])
    if r.get("allow_invitations") is not None:
        values["container.invitations.open"] = bool(r["allow_invitations"])
    if r.get("default_member_role_code"):
        values["container.member.roles"] = [r["default_member_role_code"]]
    return values


def _settings(values: dict[str, Any]) -> dict[str, Any]:
    try:
        return clean_settings(values, "settings")
    except Rejected as exc:
        raise Skip(f"its policy does not fit the container settings ({exc.code})") from None


class Importer:
    def __init__(self, alias: str) -> None:
        self.alias = alias
        self.report = Report()

    # Reading ----------------------------------------------------------------------------------------------------

    @contextmanager
    def _source(self) -> Iterator[Any]:
        conn = connections[self.alias]
        if self.alias == DEFAULT_DB_ALIAS:
            yield conn
            return
        with transaction.atomic(using=self.alias):
            with conn.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
            yield conn

    def rows(self, table: str, order: str = "id") -> list[dict[str, Any]]:
        try:
            with self._source() as conn, transaction.atomic(using=self.alias), conn.cursor() as cursor:
                cursor.execute(f"SELECT * FROM {table} ORDER BY {order}")
                names = [c[0] for c in cursor.description]
                return [dict(zip(names, row)) for row in cursor.fetchall()]
        except ProgrammingError:
            self.report.missing.append(table)
            return []

    # Running ----------------------------------------------------------------------------------------------------

    def run(self) -> Report:
        kinds = self.rows(OLD.format("container_kind"))
        self.kind_codes = {str(r["id"]): r["code"] for r in kinds}
        containers = self.rows(OLD.format("container"))
        self.old = {str(r["id"]): r for r in containers}
        steps = [
            ("kinds", kinds, self.kind),
            ("containers", sorted(containers, key=lambda r: len(self._chain(str(r["id"]), quiet=True))),
             self.container),
            ("policies", self.rows(OLD.format("container_policy")), self.policy),
            ("memberships", self.rows(OLD.format("membership")), self.membership),
            ("invitations", self.rows(OLD.format("invitation")), self.invitation),
            ("join_requests", self.rows('"public"."container_join_requests"', "requested_at, id"),
             self.join_request),
            ("templates", self.rows('"public"."provisioning_container_templates"'), self.template),
            ("template_children", self.rows('"public"."provisioning_container_template_children"'),
             self.template_child),
        ]
        with transaction.atomic():
            for name, rows, handle in steps:
                done = 0
                for r in rows:
                    try:
                        with transaction.atomic():
                            handle(r)
                        done += 1
                    except Skip as exc:
                        self.report.skipped.append((name, str(r.get("id")), str(exc)))
                self.report.counts[name] = done
            self._represent()
        return self.report

    # Kinds and containers ---------------------------------------------------------------------------------------

    def kind(self, r: dict[str, Any]) -> None:
        parent = None
        if r.get("parent_kind_id"):
            parent = self.kind_codes.get(str(r["parent_kind_id"]))
            if parent is None:
                raise Skip("its broader kind is unknown")
        m.Kind.objects.update_or_create(id=_id(r["id"]), defaults={
            "code": r["code"], "name": (r.get("name") or r["code"])[:200], "parent": parent,
            "abstract": bool(r.get("is_abstract")), "can_be_root": bool(r.get("can_be_root", True)),
            "parents": list(r.get("allowed_parent_kind_codes") or []), "isolates": r.get("parent_kind_id") is None,
            "defaults": _settings(_policy_settings(dict(_json(r.get("default_policy")) or {}))),
            "status": "archived" if r.get("status") == "archived" else "active",
            "created_at": r.get("created_at") or timezone.now()})

    def _chain(self, cid: str, quiet: bool = False) -> list[str]:
        chain: list[str] = []
        current: str | None = cid
        while current is not None:
            row = self.old.get(current)
            if current in chain or row is None:
                if quiet:
                    return chain
                raise Skip("its parent chain is broken" if row is None else "its parents make a loop")
            chain.append(current)
            current = str(row["parent_container_id"]) if row.get("parent_container_id") else None
        return list(reversed(chain))

    def _slug(self, r: dict[str, Any], parent: UUID | None) -> str:
        wanted = (r.get("slug") or "").strip().lower()
        slug = wanted if rules.SLUG.match(wanted) else rules.slugify(wanted or r.get("name") or "")
        taken = m.Container.objects.filter(slug=slug).exclude(id=_id(r["id"]))
        taken = taken.filter(parent_id=parent) if parent else taken.filter(parent_id__isnull=True)
        return slug if not taken.exists() else f"{slug[:50]}-{str(r['id'])[:8]}"

    def container(self, r: dict[str, Any]) -> None:
        kind = self.kind_codes.get(str(r.get("container_kind_id")))
        if kind is None or not m.Kind.objects.filter(code=kind).exists():
            raise Skip("its kind did not come across")
        status = CONTAINER_STATUS.get(r.get("status") or "")
        if status is None:
            raise Skip(f"unknown status {r.get('status')!r}")
        path = [UUID(i) for i in self._chain(str(r["id"]))]
        parent = path[-2] if len(path) > 1 else None
        if parent and not m.Container.objects.filter(id=parent).exists():
            raise Skip("its parent did not come across")
        visibility = r.get("visibility") if r.get("visibility") in ("public", "protected", "private") else "protected"
        m.Container.objects.update_or_create(id=path[-1], defaults={
            "kind": kind, "path": path, "parent_id": parent, "slug": self._slug(r, parent),
            "name": (r.get("name") or r.get("slug") or "Container")[:200],
            "display_name": (r.get("display_name") or "")[:200], "description": r.get("description") or "",
            "visibility": visibility, "status": status, "metadata": dict(_json(r.get("metadata")) or {}),
            "origin_type": r.get("origin_type") or "", "origin_id": str(r.get("origin_id") or ""),
            "origin_version": r.get("origin_version"), "created_by": _id(r.get("created_by_actor_id")),
            "created_at": r.get("created_at") or timezone.now(), "updated_at": timezone.now()})

    def policy(self, r: dict[str, Any]) -> None:
        cid = _id(r.get("container_id"))
        if not m.Container.objects.filter(id=cid).exists():
            raise Skip("its container did not come across")
        store().settings.apply(cid, _settings(_policy_settings(r)), None)

    def _container(self, r: dict[str, Any]) -> UUID:
        cid = _id(r.get("container_id"))
        if cid is None or not m.Container.objects.filter(id=cid).exists():
            raise Skip("its container did not come across")
        return cid

    # People in containers ---------------------------------------------------------------------------------------

    def membership(self, r: dict[str, Any]) -> None:
        cid = self._container(r)
        status = MEMBER_STATUS.get(r.get("status") or "")
        if status is None:
            raise Skip(f"status {r.get('status')!r} does not come across")
        m.Membership.objects.update_or_create(id=_id(r["id"]), defaults={
            "container_id": cid, "member_id": _id(r["actor_id"]), "status": status, "origin": "imported",
            "origin_id": str(r.get("origin_id") or ""), "joined_at": r.get("joined_at"),
            "ended_at": r.get("left_at")})

    def invitation(self, r: dict[str, Any]) -> None:
        cid = self._container(r)
        if r.get("status") not in INVITATION_STATUS:
            raise Skip(f"unknown status {r.get('status')!r}")
        if not (r.get("code") or "").strip():
            raise Skip("it has no code")
        meta = dict(_json(r.get("metadata")) or {})
        kind = r.get("type") if r.get("type") in ("email", "actor", "link") else "link"
        roles = list(r.get("assigned_role_codes") or []) or ([r["role"]] if r.get("role") else [])
        m.Invitation.objects.update_or_create(id=_id(r["id"]), defaults={
            "container_id": cid, "type": kind, "code_digest": digest("invitation", r["code"].strip()),
            "roles": roles, "email": (meta.get("email") or "").strip().lower() if kind == "email" else "",
            "invitee_id": _id(r.get("invitee_actor_id")), "status": r["status"], "max_uses": 1,
            "uses": 1 if r["status"] == "accepted" else 0, "expires_at": r.get("expires_at"),
            "created_by": _id(r.get("invited_by_actor_id")), "created_at": r.get("created_at") or timezone.now()})

    def join_request(self, r: dict[str, Any]) -> None:
        cid = self._container(r)
        if r.get("status") not in REQUEST_STATUS:
            raise Skip(f"unknown status {r.get('status')!r}")
        m.JoinRequest.objects.update_or_create(id=_id(r["id"]), defaults={
            "container_id": cid, "person_id": _id(r["actor_id"]), "status": r["status"],
            "created_at": r.get("requested_at"), "decided_at": r.get("decided_at"),
            "decided_by": _id(r.get("decided_by_actor_id"))})

    # Templates --------------------------------------------------------------------------------------------------

    def template(self, r: dict[str, Any]) -> None:
        if not m.Kind.objects.filter(code=r.get("container_kind_code")).exists():
            raise Skip("its kind did not come across")
        entitlements = []
        for cap in _json(r.get("capabilities")) or []:
            code = cap.get("feature_code") if isinstance(cap, dict) else None
            if not code:
                raise Skip("a capability has no feature code")
            entitlements.append(code.removeprefix("core."))
        requirements: dict[str, Any] = {}
        if r.get("required_form_id"):
            requirements["form.response"] = {"form_id": str(r["required_form_id"])}
        if r.get("required_subscription_plan_id"):
            requirements["billing.subscription"] = {"plan_id": str(r["required_subscription_plan_id"])}
        visibility = r.get("default_visibility")
        m.Template.objects.update_or_create(id=_id(r["id"]), defaults={
            "code": r["code"], "name": (r.get("name") or r["code"])[:200], "kind": r["container_kind_code"],
            "description": r.get("description") or "",
            "visibility": visibility if visibility in ("public", "protected", "private") else "protected",
            "settings": _settings(_policy_settings(r)), "entitlements": entitlements,
            "needs_approval": bool(r.get("requires_approval")), "requirements": requirements,
            "status": "archived" if r.get("status") == "archived" else "active",
            "created_at": r.get("created_at") or timezone.now()})

    def template_child(self, r: dict[str, Any]) -> None:
        for key in ("parent_template_id", "child_template_id"):
            if not m.Template.objects.filter(id=_id(r.get(key))).exists():
                raise Skip(f"its {key.split('_')[0]} template did not come across")
        m.TemplateChild.objects.update_or_create(id=_id(r["id"]), defaults={
            "template_id": _id(r["parent_template_id"]), "child_id": _id(r["child_template_id"]),
            "order": r.get("order") or 0, "name": (r.get("name_override") or "")[:200]})

    # Represented actors -----------------------------------------------------------------------------------------

    def _represent(self) -> None:
        """Every imported container gets its represented actor, as a new one would."""
        missing = list(m.Container.objects.filter(actor_id__isnull=True).values_list("id", "name"))
        if not missing:
            return
        with system_context():
            for cid, name in missing:
                actor = identity.represent("container", str(cid), name)
                m.Container.objects.filter(id=cid).update(actor_id=actor.id)
