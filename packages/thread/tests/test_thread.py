import io
import tempfile
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from django.test import override_settings

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, TypeSpec, Upload, plugin, registry, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.thread.application import personal
from siliconie.thread.infrastructure.models import Message
from siliconie.thread.interface import api as threads
from siliconie.thread.interface.subjects import Subject
from support import ThreadTestCase


@plugin("test_cases")
class Cases(Subject):
    """Cases kept in memory: each in a place, asked by someone, looked at by staff."""

    type = "test.case"

    def __init__(self):
        self.cases = {}

    def add(self, place, asker, staff=()):
        cid = str(uuid4())
        self.cases[cid] = {"place": place, "asker": asker.id, "staff": {p.id for p in staff}}
        return cid

    def place(self, ctx, subject_id):
        c = self.cases.get(subject_id)
        return None if c is None else c["place"]

    def can_take_part(self, ctx, subject_id):
        c = self.cases.get(subject_id)
        return c is not None and (ctx.actor.id == c["asker"] or ctx.actor.id in c["staff"] or ctx.actor.system)

    def can_moderate(self, ctx, subject_id):
        return ctx.actor.id in self.cases[subject_id]["staff"]

    def people(self, ctx, subject_id):
        return [self.cases[subject_id]["asker"]]

    def title(self, ctx, subject_id):
        return "Your case"


class Base(ThreadTestCase):
    def setUp(self):
        super().setUp()
        self.cases = Cases()
        stack = ExitStack()
        stack.enter_context(registry.use("thread.subject", self.cases))
        stack.enter_context(types.use("test", TypeSpec("test.case"), implements={"test.case": ["thread.subject"]}))
        self.addCleanup(stack.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)
        self.asha, self.asha_token = self.person("Asha")
        self.juma, self.juma_token = self.person("Juma")
        self.neema, self.neema_token = self.person("Neema")

    def as_(self, token, operation, data=None):
        return self.call(operation, data, token=token)

    def direct(self):
        return self.as_(self.asha_token, "thread.direct.open", {"person": str(self.juma.id)})

    def send(self, thread, body="Hello", token=None, **extra):
        return self.as_(token or self.asha_token, "thread.message.send", {"id": thread["id"], "body": body, **extra})

    def page(self, thread, token=None, **extra):
        return self.as_(token or self.asha_token, "thread.messages", {"id": thread["id"], **extra})["items"]

    def listed(self, token):
        return self.as_(token, "thread.list")["items"]

    def inbox(self, token):
        return [(n["title"], n["body"]) for n in self.call("notifications.inbox.list", token=token)["items"]]

    def upload(self, thread, name="a.png", content_type="image/png", data=b"\x89PNG", token=None, kind=None):
        from siliconie.storage.infrastructure.bridge import Links

        token = token or self.asha_token
        started = self.as_(token, "thread.attachment.upload", {"id": thread["id"], "name": name,
                                                               "content_type": content_type, "size": len(data),
                                                               **({"kind": kind} if kind else {})})
        key = started["upload"]["url"].rsplit("/", 1)[-1]
        Links().receive(Upload("storage", key, io.BytesIO(data), len(data), content_type))
        self.as_(token, "thread.attachment.finish", {"id": thread["id"], "file": started["file"]["id"]})
        return started["file"]["id"]


class Layers(LayerTests):
    package = "siliconie.thread"


class Direct(Base):
    def test_one_direct_thread_per_pair_with_unread_counts_and_read_marks(self):
        t = self.direct()
        again = self.as_(self.juma_token, "thread.direct.open", {"person": str(self.asha.id)})
        self.assertEqual(t["id"], again["id"])
        with self.assertRaises(Invalid):
            self.as_(self.asha_token, "thread.direct.open", {"person": str(self.asha.id)})
        self.send(t)
        self.send(t, "Are you there?")
        mine = self.listed(self.juma_token)[0]
        self.assertEqual((mine["unread"], mine["last"]["preview"], mine["with"][0]["name"]),
                         (2, "Are you there?", "Asha"))
        self.assertEqual(self.listed(self.asha_token)[0]["unread"], 0)  # what you send, you have read
        self.as_(self.juma_token, "thread.read", {"id": t["id"], "seq": 1})
        self.assertEqual(self.listed(self.juma_token)[0]["unread"], 1)
        receipts = {r["person"]["name"]: r["last_read_seq"]
                    for r in self.as_(self.asha_token, "thread.receipts", {"id": t["id"]})["items"]}
        self.assertEqual(receipts, {"Asha": 2, "Juma": 1})
        self.assertIn(("Asha", "Are you there?"), self.inbox(self.juma_token))
        with self.assertRaises(NotFound):
            self.page(t, self.neema_token)

    def test_muting_and_mentions_only_quiet_the_notifications(self):
        t = self.direct()
        self.as_(self.juma_token, "thread.settings", {"id": t["id"], "notify": "none"})
        self.send(t)
        self.assertEqual(self.inbox(self.juma_token), [])
        with self.assertRaises(Invalid):
            self.as_(self.juma_token, "thread.settings", {"id": t["id"], "notify": "loud"})

    def test_clearing_hides_what_came_before_for_you_only(self):
        t = self.direct()
        self.send(t, "Old")
        self.as_(self.juma_token, "thread.clear", {"id": t["id"]})
        self.send(t, "New")
        self.assertEqual([m["body"] for m in self.page(t, self.juma_token)], ["New"])
        self.assertEqual([m["body"] for m in self.page(t)], ["Old", "New"])

    def test_waiting_answers_with_what_changed_and_who_is_typing(self):
        t = self.direct()
        start = self.as_(self.juma_token, "thread.wait", {"timeout": 0})["now"]
        self.as_(self.asha_token, "thread.typing", {"id": t["id"]})
        out = self.as_(self.juma_token, "thread.wait", {"since": start, "timeout": 0, "watching": t["id"]})
        self.assertEqual([p["name"] for p in out["typing"]], ["Asha"])
        self.send(t)
        out = self.as_(self.juma_token, "thread.wait", {"since": start, "timeout": 0})
        self.assertEqual([(x["id"], x["unread"]) for x in out["threads"]], [(t["id"], 1)])
        later = self.as_(self.juma_token, "thread.messages", {"id": t["id"], "after": 0})
        self.assertEqual((later["last_seq"], [m["seq"] for m in later["items"]]), (1, [1]))


class Groups(Base):
    def group(self, **extra):
        return self.as_(self.asha_token, "thread.group.create", {"title": "Team", "people": [str(self.juma.id)],
                                                                 **extra})

    def test_admins_run_a_group_and_a_group_keeps_an_admin(self):
        g = self.group()
        roles = {p["person"]["name"]: p["role"] for p in g["participants"]}
        self.assertEqual(roles, {"Asha": "admin", "Juma": "member"})
        with self.assertRaises(Forbidden):
            self.as_(self.juma_token, "thread.participant.add", {"id": g["id"], "people": [str(self.neema.id)]})
        g = self.as_(self.asha_token, "thread.participant.add", {"id": g["id"], "people": [str(self.neema.id)]})
        self.assertEqual(len(g["participants"]), 3)
        with self.assertRaises(Conflict) as refused:
            self.as_(self.asha_token, "thread.leave", {"id": g["id"]})
        self.assertEqual(refused.exception.code, "last_admin")
        self.as_(self.asha_token, "thread.participant.role", {"id": g["id"], "person": str(self.juma.id),
                                                              "role": "admin"})
        self.as_(self.asha_token, "thread.leave", {"id": g["id"]})
        with self.assertRaises(NotFound):
            self.page(g)
        self.as_(self.juma_token, "thread.participant.remove", {"id": g["id"], "person": str(self.neema.id)})
        with self.assertRaises(NotFound):
            self.page(g, self.neema_token)

    def test_a_broadcast_group_hears_only_its_admins_and_an_archived_one_is_closed(self):
        g = self.group(broadcast=True)
        self.send(g)
        with self.assertRaises(Conflict) as refused:
            self.send(g, token=self.juma_token)
        self.assertEqual(refused.exception.code, "broadcast_only")
        self.as_(self.asha_token, "thread.archive", {"id": g["id"]})
        with self.assertRaises(Conflict):
            self.send(g)
        self.assertEqual(self.listed(self.asha_token), [])
        self.assertEqual(len(self.as_(self.asha_token, "thread.list", {"archived": True})["items"]), 1)

    def test_everyone_in_a_places_group_belongs_to_the_place(self):
        boss, boss_token, org = self.owner("Boss")
        with self.assertRaises(Invalid):
            self.call("thread.group.create", {"title": "Staff", "people": [str(self.juma.id)], "place": org["id"]},
                      token=boss_token)
        with self.assertRaises(NotFound):
            self.as_(self.asha_token, "thread.group.create", {"title": "Mine", "place": org["id"]})
        g = self.call("thread.group.create", {"title": "Staff", "place": org["id"]}, token=boss_token)
        self.assertEqual(g["place"], org["id"])

    def test_a_place_needs_the_thread_licence_where_licences_are_enforced(self):
        from siliconie.authority.application import entitlements
        from siliconie.kernel import NotEntitled

        boss, boss_token, org = self.owner("Boss")
        g = self.call("thread.group.create", {"title": "Staff", "place": org["id"]}, token=boss_token)
        self.call("kernel.settings.set", {"key": "authority.entitlements.enforced", "value": True},
                  token=boss_token, container=org["id"], audience="manage")
        registry.one("kernel.cache").clear()
        with self.assertRaises(NotEntitled):
            self.call("thread.group.create", {"title": "More", "place": org["id"]}, token=boss_token)
        with self.assertRaises(NotEntitled):
            self.send(g, token=boss_token)
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                entitlements.put(ctx, org["id"], ["thread"])
        registry.one("kernel.cache").clear()
        self.send(g, token=boss_token)
        self.call("thread.group.create", {"title": "More", "place": org["id"]}, token=boss_token)

    def test_people_of_a_place_can_be_found_to_talk_to(self):
        boss, boss_token, org = self.owner("Boss")
        from siliconie.container.interface import api as containers

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                containers.admit(ctx, org["id"], self.juma.id)
                containers.admit(ctx, org["id"], self.neema.id)
        found = self.call("thread.people", {"place": org["id"]}, token=boss_token)["items"]
        self.assertEqual([p["name"] for p in found], ["Juma", "Neema"])
        found = self.call("thread.people", {"place": org["id"], "words": "nee"}, token=self.juma_token)["items"]
        self.assertEqual([p["name"] for p in found], ["Neema"])
        with self.assertRaises(NotFound):
            self.as_(self.asha_token, "thread.people", {"place": org["id"]})
        with self.assertRaises(Invalid):
            self.as_(self.asha_token, "thread.people", {"place": str(self.root.id)})

    def test_moderators_pin_and_delete_others_messages(self):
        g = self.group()
        said = self.send(g, "Rules", token=self.juma_token)
        with self.assertRaises(Forbidden):
            self.as_(self.juma_token, "thread.message.pin", {"id": said["id"]})
        self.as_(self.asha_token, "thread.message.pin", {"id": said["id"]})
        self.assertEqual([m["body"] for m in self.as_(self.juma_token, "thread.pinned", {"id": g["id"]})["items"]],
                         ["Rules"])
        mine = self.send(g, "Mine")
        with self.assertRaises(Forbidden):
            self.as_(self.juma_token, "thread.message.delete", {"id": mine["id"]})
        gone = self.as_(self.asha_token, "thread.message.delete", {"id": said["id"]})
        self.assertEqual((gone["deleted"], gone["body"]), (True, ""))
        self.assertEqual(self.as_(self.juma_token, "thread.pinned", {"id": g["id"]})["items"], [])


class Messages(Base):
    def test_replies_edits_and_sending_twice(self):
        t = self.direct()
        first = self.send(t, "Lunch?")
        answer = self.send(t, "Yes", token=self.juma_token, reply_to=first["id"])
        self.assertEqual((answer["reply_to"]["preview"], answer["reply_to"]["sender"]["name"]), ("Lunch?", "Asha"))
        with self.assertRaises(Conflict):
            self.as_(self.juma_token, "thread.message.edit", {"id": first["id"], "body": "Dinner?"})
        edited = self.as_(self.asha_token, "thread.message.edit", {"id": first["id"], "body": "Dinner?"})
        self.assertTrue(edited["edited_at"])
        once = self.send(t, "Hi", client_id="abc")
        twice = self.send(t, "Hi", client_id="abc")
        self.assertEqual((once["id"], once["seq"]), (twice["id"], twice["seq"]))
        with self.assertRaises(Invalid):
            self.send(t, "")
        other = self.as_(self.asha_token, "thread.direct.open", {"person": str(self.neema.id)})
        with self.assertRaises(Invalid):
            self.send(other, "No", reply_to=first["id"])

    def test_pages_by_number_and_search(self):
        t = self.direct()
        for i in range(5):
            self.send(t, f"Message {i}")
        self.assertEqual([m["seq"] for m in self.page(t, limit=2)], [4, 5])
        self.assertEqual([m["seq"] for m in self.page(t, before=4, limit=2)], [2, 3])
        self.assertEqual([m["seq"] for m in self.page(t, after=3)], [4, 5])
        found = self.as_(self.juma_token, "thread.search", {"words": "message 3"})["items"]
        self.assertEqual([m["seq"] for m in found], [4])
        self.assertEqual(self.as_(self.neema_token, "thread.search", {"words": "message"})["items"], [])

    def test_mentions_are_of_people_in_the_thread_and_reactions_come_from_engagement(self):
        g = self.as_(self.asha_token, "thread.group.create", {"title": "Team", "people": [str(self.juma.id)]})
        said = self.send(g, "@Juma look", mentions=[str(self.juma.id), str(self.neema.id)])
        self.assertEqual(said["mentions"], [str(self.juma.id)])
        self.assertIn("You were mentioned", [title for title, _ in self.inbox(self.juma_token)])
        self.as_(self.juma_token, "engagement.react", {"target_type": "thread.message", "target_id": said["id"],
                                                       "value": "👍"})
        shown = self.page(g)[0]
        self.assertEqual((shown["reactions"]["counts"], shown["reactions"]["mine"]), ({"emoji:👍": 1}, []))
        with self.assertRaises(NotFound):
            self.as_(self.neema_token, "engagement.react", {"target_type": "thread.message",
                                                            "target_id": said["id"], "value": "👍"})
        self.as_(self.asha_token, "thread.message.delete", {"id": said["id"]})
        with self.assertRaises(NotFound):  # a deleted message takes its reactions with it
            self.as_(self.juma_token, "engagement.reactions", {"target_type": "thread.message",
                                                               "target_id": said["id"]})

    def test_sharing_into_a_thread_posts_it(self):
        t = self.direct()
        g = self.as_(self.asha_token, "thread.group.create", {"title": "Team", "people": [str(self.juma.id)]})
        said = self.send(g, "Worth reading")
        self.as_(self.asha_token, "engagement.share", {"target_type": "thread.message", "target_id": said["id"],
                                                       "destination_type": "thread.thread",
                                                       "destination_id": t["id"], "note": "See"})
        last = self.page(t, self.juma_token)[-1]
        self.assertEqual((last["kind"], last["body"], last["data"]["target_id"]), ("shared", "See", said["id"]))
        with self.assertRaises(NotFound):  # someone outside cannot even see it
            self.as_(self.neema_token, "engagement.share", {"target_type": "thread.thread", "target_id": t["id"]})


class Attachments(Base):
    def test_pictures_and_voice_notes_are_sent_and_linked(self):
        t = self.direct()
        pic = self.upload(t)
        voice = self.upload(t, "note.ogg", "audio/ogg", b"OggS")
        with self.assertRaises(Invalid) as refused:
            self.send(t, "", attachments=[{"file": voice, "kind": "voice"}])
        self.assertEqual(refused.exception.fields, {"attachments": "duration_required"})
        said = self.send(t, "", attachments=[{"file": pic, "width": 640, "height": 480},
                                             {"file": voice, "kind": "voice", "duration_ms": 4200,
                                              "waveform": [10, 80, 30]}])
        kinds = [(a["kind"], a["width"], a["duration_ms"], a["waveform"]) for a in said["attachments"]]
        self.assertEqual(kinds, [("image", 640, None, []), ("voice", None, 4200, [10, 80, 30])])
        link = self.as_(self.juma_token, "thread.attachment.link", {"id": said["attachments"][0]["id"]})
        self.assertTrue(link["url"])
        with self.assertRaises(NotFound):
            self.as_(self.neema_token, "thread.attachment.link", {"id": said["attachments"][0]["id"]})
        with self.assertRaises(Invalid) as refused:
            self.send(t, "again", attachments=[{"file": pic}])
        self.assertEqual(refused.exception.fields, {"attachments": "already_sent"})
        theirs = self.upload(t, token=self.juma_token)
        with self.assertRaises(Invalid):
            self.send(t, "", attachments=[{"file": theirs}])

    def test_a_forwarded_copy_keeps_its_file_when_the_original_goes(self):
        t = self.direct()
        other = self.as_(self.asha_token, "thread.direct.open", {"person": str(self.neema.id)})
        said = self.send(t, "Doc", attachments=[{"file": self.upload(t, "a.pdf", "application/pdf", b"%PDF")}])
        copy = self.as_(self.asha_token, "thread.message.forward", {"id": said["id"], "to": other["id"]})
        self.assertEqual((copy["forwarded"], copy["attachments"][0]["kind"]), (True, "document"))
        self.as_(self.asha_token, "thread.message.delete", {"id": said["id"]})
        link = self.as_(self.neema_token, "thread.attachment.link", {"id": copy["attachments"][0]["id"]})
        self.assertTrue(link["url"])


class Subjects(Base):
    def test_a_subjects_thread_is_for_its_people_and_staff_and_takes_notes(self):
        staff, staff_token = self.person("Staff")
        case = self.cases.add(self.root.id, self.asha, staff=[staff])
        t = self.as_(self.asha_token, "thread.subject.open", {"subject_type": "test.case", "subject_id": case})
        self.assertEqual((t["kind"], t["title"]), ("subject", "Your case"))
        with self.assertRaises(NotFound):
            self.as_(self.juma_token, "thread.subject.open", {"subject_type": "test.case", "subject_id": case})
        said = self.send(t, "When will it be done?")
        answer = self.send(t, "Tomorrow", token=staff_token)  # staff take part when they first write
        self.assertEqual(answer["sender"]["name"], "Staff")
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                threads.note(ctx, "test.case", case, "returned", "Staff sent it back.")
        self.settle()
        last = self.page(t)[-1]
        self.assertEqual((last["kind"], last["sender"], last["data"]["code"]), ("system", None, "returned"))
        self.as_(staff_token, "thread.message.delete", {"id": said["id"]})  # a subject's moderators
        self.assertIn(("Your case", "Staff: Tomorrow"), self.inbox(self.asha_token))
        self.cases.cases[case]["staff"] = set()  # staff who no longer look at it no longer see it
        with self.assertRaises(NotFound):
            self.page(t, staff_token)
        self.assertEqual(str(threads.of_subject("test.case", case)), t["id"])


class PersonalData(Base):
    def test_erasing_a_person_empties_their_messages_and_takes_them_out(self):
        t = self.direct()
        self.send(t, "Secret")
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.asha.id)["messages"][0]["body"], "Secret")
            self.assertEqual(personal.erase(ctx, self.asha.id), 2)  # one message, one thread
        row = Message.objects.get(thread_id=t["id"])
        self.assertEqual((row.body, row.deleted_at is not None), ("", True))
        self.assertEqual([m["deleted"] for m in self.page(t, self.juma_token)], [True])


class BuildRequests(Base):
    def setUp(self):
        super().setUp()
        from siliconie.thread.infrastructure.builds import BuildRequests as Builds

        stack = ExitStack()
        stack.enter_context(registry.use("thread.subject", Builds()))
        self.addCleanup(stack.close)

    def test_a_build_requests_steps_and_words_are_its_thread(self):
        staff, staff_token = self.person("Staff")
        self.grant_command(staff, "super_admin")

        def platform(op, data):
            return self.call(op, data, token=staff_token, audience="platform")

        platform("container.template.define", {"code": "club", "name": "Club", "kind": "organisation"})
        platform("container.template.update", {"code": "club", "needs_approval": True})
        out = self.as_(self.asha_token, "container.template.build",
                       {"code": "club", "name": "Chess", "note": "Please"})
        platform("container.build.return", {"id": out["build"], "note": "Add your members."})
        t = self.as_(self.asha_token, "thread.subject.open", {"subject_type": "container.build",
                                                              "subject_id": out["build"]})
        self.assertEqual(t["title"], "Club")
        said = [(m["kind"], m["sender"]["name"] if m["sender"] else None, m["body"]) for m in self.page(t)]
        self.assertEqual(said, [("text", "Asha", "Please"), ("system", None, "Asked to build it."),
                                ("text", "Staff", "Add your members."), ("system", None, "Sent back for changes.")])
        self.send(t, "Which members?")
        answer = self.send(t, "Everyone who plays.", token=staff_token)
        self.assertEqual(answer["sender"]["name"], "Staff")
        with self.assertRaises(NotFound):
            self.as_(self.juma_token, "thread.subject.open", {"subject_type": "container.build",
                                                              "subject_id": out["build"]})
        self.as_(self.asha_token, "container.build.resubmit", {"id": out["build"], "note": "Added them."})
        last = self.page(t)[-2:]
        self.assertEqual([(m["kind"], m["body"]) for m in last], [("text", "Added them."), ("system", "Sent again.")])
        self.assertIn(("Club", "Staff: Add your members."), self.inbox(self.asha_token))


class Pushes(Base):
    def test_people_in_a_thread_are_pushed_what_changes(self):
        from siliconie.kernel.contracts import Push

        class Recorder(Push):
            def __init__(self):
                self.sent = []

            def push(self, people, kind, data):
                self.sent.append((kind, sorted(str(p) for p in people), dict(data)))

        heard = Recorder()
        with registry.use("kernel.push", heard):
            t = self.direct()
            heard.sent.clear()
            self.send(t, "Hi")
            both = sorted([str(self.asha.id), str(self.juma.id)])
            self.assertIn(("thread.message", both, {"thread": t["id"], "seq": 1}), heard.sent)
            heard.sent.clear()
            self.as_(self.asha_token, "thread.typing", {"id": t["id"]})
            self.assertEqual(heard.sent, [("thread.typing", [str(self.juma.id)],
                                           {"thread": t["id"], "person": str(self.asha.id)})])
            heard.sent.clear()
            self.as_(self.juma_token, "thread.read", {"id": t["id"]})
            self.assertEqual([k for k, _, _ in heard.sent], ["thread.changed"])


class AttachmentLimits(Base):
    def test_each_kind_of_attachment_has_its_own_limits(self):
        t = self.direct()
        mb = 1024 * 1024
        limits = self.as_(self.asha_token, "thread.attachment.limits", {"id": t["id"]})
        self.assertEqual(limits["video"], {"max_bytes": 100 * mb, "types": ["video/*"]})
        self.assertEqual(limits["document"]["types"], [])

        def start(content_type, size, kind=None):
            return self.as_(self.asha_token, "thread.attachment.upload",
                            {"id": t["id"], "name": "a", "content_type": content_type, "size": size,
                             **({"kind": kind} if kind else {})})

        self.assertEqual(start("video/mp4", 90 * mb)["file"]["purpose"], "thread.video")  # above the general 25
        with self.assertRaises(Invalid) as caught:
            start("audio/ogg", 16 * mb)
        self.assertEqual(caught.exception.fields, {"size": "too_large"})
        with self.assertRaises(Invalid):
            start("image/png", 5, kind="voice")
        # A picture uploaded as a document goes as a document; it cannot be sent as a picture, whose limits
        # were never checked.
        doc = self.upload(t, kind="document")
        with self.assertRaises(Invalid) as caught:
            self.send(t, "", attachments=[{"file": doc, "kind": "image"}])
        self.assertEqual(caught.exception.fields, {"attachments": "wrong_kind"})
        sent = self.send(t, "", attachments=[{"file": doc}])
        self.assertEqual(sent["attachments"][0]["kind"], "document")


class FormAnswers(Base):
    def setUp(self):
        super().setUp()
        from siliconie.thread.infrastructure.answers import FormAnswers as Answers

        stack = ExitStack()
        stack.enter_context(registry.use("thread.subject", Answers()))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        form = self.as_boss("form.form.create", {"title": "Registration"})
        self.as_boss("form.form.save", {"id": form["id"], "revision": 0, "questions": [
            {"id": "name", "type": "short_text", "label": "Your name", "required": True}]})
        self.form = self.as_boss("form.form.publish", {"id": form["id"]})

    def as_boss(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"])

    def answer(self, token):
        return self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"],
                                              "answers": {"name": "Asha"}}, token=token, container=self.org["id"])

    def test_the_form_owner_and_whoever_answered_talk_about_the_answer(self):
        answer = self.answer(self.asha_token)
        rid = answer["id"] if "id" in answer else answer["response"]["id"]
        opened = self.as_(self.boss_token, "thread.subject.open", {"subject_type": "form.response", "subject_id": rid})
        self.assertEqual(opened["title"], "Registration")
        self.send(opened, "Thanks! Can you bring your ID?", token=self.boss_token)
        mine = self.as_(self.asha_token, "thread.subject.open", {"subject_type": "form.response", "subject_id": rid})
        self.assertEqual(mine["id"], opened["id"])
        self.send(mine, "Yes, I will.")
        said = self.as_(self.asha_token, "thread.messages", {"id": opened["id"]})
        self.assertEqual([m["body"] for m in said["items"]][-2:], ["Thanks! Can you bring your ID?", "Yes, I will."])
        with self.assertRaises(NotFound):  # neither answered nor reads the answers
            self.as_(self.juma_token, "thread.subject.open", {"subject_type": "form.response", "subject_id": rid})
        with self.assertRaises(NotFound):
            self.as_(self.juma_token, "thread.show", {"id": opened["id"]})
