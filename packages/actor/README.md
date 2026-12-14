# siliconie-actor

The actor base of the Siliconie Framework: anyone or anything that acts, whatever its kind.

- the abstract type `actor`, and the kinds every platform has below it: `person`, `organisation` (a place or
  body acting as itself, such as a container); other kinds (`service`, `agent`, `device`) are packages of their
  own, which plug in an `ActorKind` from `siliconie.actor.interface.kinds`;
- one base record per actor (`actor_actor`: kind, display name, picture, status), shared by every kind; a kind
  with data of its own keeps a table keyed by the same id (`actor_organisation`);
- one handle namespace across every kind, so `@name` always means one actor;
- the `actor.kind` contract: the hooks each kind supplies (`can_sign_in`, `on_create`, `created`, `describe`,
  `on_archive`, `on_erase`, `personal_data`), found the way a method is, nearest type first;
- events `actor.created`, `actor.changed`, `actor.archived`, `actor.restored`, `actor.erased`, with
  `actor.person.created` and `actor.organisation.created` extending `actor.created`;
- operations `actor.show` and `actor.search` for everyone signed in, and `actor.list`, `actor.archive`,
  `actor.restore` for the platform's staff;
- `interface.api` for other packages: `actors`, `actor`, `holder_of`, `create`, `update`, `archive`,
  `represent`, `represented`, `details`, `kinds`;
- `ActorConformance`, the tests every kind passes, in `siliconie.actor.conformance`.

A new kind of actor is a package that requires `actor`, declares `TypeSpec("device", extends="actor")`, supplies
a plug-in of `actor.kind` with `type = "device"`, and runs `ActorConformance` in its tests.

The code keeps four layers, `domain`, `application`, `infrastructure` and `interface`, checked by the kernel's
`LayerTests`.

```python
INSTALLED_APPS = [..., "siliconie.kernel", "siliconie.actor"]
```
