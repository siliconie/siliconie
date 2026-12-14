"""Move people's shared fields, handles and represented actors onto the actor base, keeping every id.

- each person becomes an actor of kind ``person`` with its name, picture and status;
- each represented actor becomes an ``organisation`` standing for the same thing;
- each service account becomes an actor of kind ``service``;
- each handle moves to ``actor_handle``.

Then identity's copies are dropped. Going back copies them out of the actor tables again.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    Person = apps.get_model("siliconie_identity", "Person")
    Represented = apps.get_model("siliconie_identity", "RepresentedActor")
    Handle = apps.get_model("siliconie_identity", "Handle")
    ServiceAccount = apps.get_model("siliconie_identity", "ServiceAccount")
    Actor = apps.get_model("siliconie_actor", "Actor")
    ActorHandle = apps.get_model("siliconie_actor", "Handle")
    Organisation = apps.get_model("siliconie_actor", "Organisation")

    have = set(Actor.objects.values_list("id", flat=True))
    Actor.objects.bulk_create([
        Actor(id=p.id, kind="person", display_name=p.display_name, avatar_file_id=p.avatar_file_id,
              status=p.status, created_at=p.created_at)
        for p in Person.objects.all() if p.id not in have])
    Actor.objects.bulk_create([
        Actor(id=a.id, kind="organisation", display_name=a.display_name, avatar_file_id=a.avatar_file_id,
              status=a.status, created_at=a.created_at)
        for a in Represented.objects.all() if a.id not in have])
    Organisation.objects.bulk_create([
        Organisation(actor_id=a.id, represents_kind=a.kind, represents=a.represents)
        for a in Represented.objects.all()], ignore_conflicts=True)
    Actor.objects.bulk_create([
        Actor(id=s.id, kind="service", display_name=s.name, status="locked" if s.disabled_at else "active",
              created_at=s.created_at)
        for s in ServiceAccount.objects.all() if s.id not in have])
    ActorHandle.objects.bulk_create([
        ActorHandle(value=h.value, actor_id=h.owner_id, created_at=h.created_at) for h in Handle.objects.all()],
        ignore_conflicts=True)


def backwards(apps, schema_editor):
    Person = apps.get_model("siliconie_identity", "Person")
    Represented = apps.get_model("siliconie_identity", "RepresentedActor")
    Handle = apps.get_model("siliconie_identity", "Handle")
    Actor = apps.get_model("siliconie_actor", "Actor")
    ActorHandle = apps.get_model("siliconie_actor", "Handle")
    Organisation = apps.get_model("siliconie_actor", "Organisation")

    people = set(Person.objects.values_list("id", flat=True))
    for a in Actor.objects.filter(id__in=people):
        Person.objects.filter(id=a.id).update(display_name=a.display_name, avatar_file_id=a.avatar_file_id,
                                              status=a.status)
    orgs = {o.actor_id: o for o in Organisation.objects.exclude(represents="")}
    for a in Actor.objects.filter(id__in=list(orgs)):
        o = orgs[a.id]
        Represented.objects.get_or_create(id=a.id, defaults={
            "kind": o.represents_kind, "represents": o.represents, "display_name": a.display_name,
            "avatar_file_id": a.avatar_file_id, "status": a.status, "created_at": a.created_at})
    kinds = dict(Actor.objects.values_list("id", "kind"))
    for h in ActorHandle.objects.all():
        Handle.objects.get_or_create(value=h.value, defaults={
            "owner_kind": "person" if kinds.get(h.actor_id) == "person" else "represented",
            "owner_id": h.actor_id, "created_at": h.created_at})


class Migration(migrations.Migration):

    dependencies = [
        ("siliconie_identity", "0004_scopes_and_personal_tokens"),
        ("siliconie_actor", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name="person", name="display_name"),
        migrations.RemoveField(model_name="person", name="avatar_file_id"),
        migrations.RemoveField(model_name="person", name="status"),
        migrations.DeleteModel(name="Handle"),
        migrations.DeleteModel(name="RepresentedActor"),
    ]
