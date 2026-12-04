# siliconie-kernel

The kernel of the Siliconie Framework. It holds mechanisms, never features:

- contracts and the plug-in registry;
- the command and query pipeline (authenticate, resolve the container, validate, limit, authorize,
  handle, record, respond);
- settings declared by each package and resolved along the container tree;
- the audit log (append-only, hash-chained) and the event outbox;
- container-scoped models, with Postgres row-level security behind them;
- a cache, a secret store and signing keys;
- jobs and schedules, and outbound delivery (email and more) from templates;
- the client contract: what an actor may do (`can`, `kernel.capabilities`), signed cursor paging, and a JSON
  Schema of every operation;
- soft delete, personal data export and erasure, and error messages in the caller's language;
- conformance suites that every replacement plug-in runs against itself.

```python
from dataclasses import dataclass
from siliconie.kernel import Context, command

@dataclass
class NewNote:
    title: str

@command("notes.note.create", permission="notes.note.create")
def create_note(ctx: Context, data: NewNote) -> dict:
    note = Note.objects.create(title=data.title)
    return {"id": note.id, "title": note.title}
```

The handler receives a context that has already been authenticated, scoped to its container and
authorized. It never checks those itself.

Licensed under the Apache License 2.0.
