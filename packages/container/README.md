# siliconie-container

The Siliconie Framework's container package: the tree of places every request runs in, and who belongs where.
It answers the kernel's `kernel.container_directory` contract from its own records, so installing it gives the
kernel real containers.

Status: alpha (0.1.0). Built on `siliconie-kernel` and `siliconie-identity`.

## What it does

- **Kinds.** A taxonomy that platform staff manage: broader and narrower kinds, abstract kinds that stand for the
  kinds below them, which kinds may be roots, which may sit under which, which isolate their data, and settings
  each new container of a kind gets. Packages ship kinds with `api.ensure_kind`; staff cannot archive those.
- **Containers.** A tree with paths, addresses (`acme/sales`), a profile (name, display name, description,
  avatar, metadata, origin), visibility (public, protected, private), status (active, suspended, archived) and a
  version for safe edits. Each container gets a represented actor from identity. Suspending a container closes
  everything inside it. Containers move with their whole subtree.
- **Limits** are kernel settings, resolved from the nearest container up: `container.depth.max`,
  `container.children.max`, `container.children.kinds`, `container.invitations.open`,
  `container.invitation.lifetime`, `container.member.roles`, `container.join_on_sign_up` and, for the platform,
  `container.workspaces.open`. Change them with the kernel's `kernel.settings.set`.
- **Members.** Joining a public container, asking to join a protected one, invitations by email, to a known
  person or as a link (codes kept only as digests), administrators adding, suspending, restoring and removing
  members, and leaving. A removed member comes back only by invitation or by being added.
- **Templates.** Blueprints of container trees that compose, with settings and entitlements for each container,
  approval when needed, and requirements that other packages check through the `container.template_requirement`
  contract. A requirement nobody checks refuses the build.
- **Roles are not here.** `container.member.joined` names the roles a member should get; the authority package
  grants them.

## Audiences

| Audience | Operations |
| --- | --- |
| member | `container.workspace.create`, `mine`, `show`, `by_address`, `search`, `children`, `ancestors`, `descendants`, `kind.list`, `join`, `leave`, `join_request.*`, `invitation.show/accept/decline`, `template.list/show/build` |
| manage | `container.update`, `child.create/list/suspend/archive/restore/move`, `member.list/add/suspend/restore/remove`, `invitation.create/list/cancel`, `join_request.list/approve/reject`, `template.build_here` |
| platform | `container.kind.*`, `find`, `tree`, `inspect`, `create_root`, `suspend`, `archive`, `restore`, `move`, `template.define/update/add_child/remove_child/all`, `build.list/approve/reject` |

Work on a suspended or archived container runs in its parent (or, for staff, in the root), because the kernel
refuses every request inside an inactive container.

## Setting up

```
python manage.py migrate
python manage.py siliconie_container_install
```

The install command makes the `platform` and `organisation` kinds and the platform's root container, once.

## Moving from the old platform

```
python manage.py siliconie_container_import --database old
```

`old` is an alias in `DATABASES` for the old platform's database, which is only read. Kinds, containers,
policies (as settings), memberships, invitations, join requests and templates come across with their ids, and old
invitation codes keep working. Membership roles are left for authority's importer; old transfers stay behind as
history. The command reports what it skipped and why, and can run again.

## For other packages

```python
from siliconie.container.interface import api as containers

containers.is_member(person_id, container_id, through_ancestors=True)
containers.ancestors(container_id)
containers.ensure_kind("ward", "Ward", package="hospital", parents=["hospital"])
```

## Layers

`domain` (entities, paths, rules, template plans, repository protocols), `application` (use cases, the store and
template-requirement contracts, the directory plug-in, events, listeners), `infrastructure` (models and the
Django store) and `interface` (operations and `api`). Checked by `LayerTests`.

## Not in 0.1.0

Purging archived containers, moving single members between containers, and seat limits.
