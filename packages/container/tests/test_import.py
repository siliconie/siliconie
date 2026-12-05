import io
import uuid

from django.core.management import call_command
from django.db import connection

from siliconie.kernel import Conflict
from siliconie.kernel.models import SettingValue

from siliconie.container.interface import api
from siliconie.container.models import Container, Invitation, JoinRequest, Kind, Membership, Template, TemplateChild
from support import MEMBER, ContainerTestCase

OLD_SCHEMA = """
CREATE SCHEMA container;
CREATE TABLE container.container_kind (id uuid PRIMARY KEY, code text, name text, parent_kind_id uuid,
    is_abstract boolean, can_be_root boolean, allowed_parent_kind_codes text[], default_policy jsonb, status text);
CREATE TABLE container.container (id uuid PRIMARY KEY, container_kind_id uuid, parent_container_id uuid, code text,
    slug text, name text, display_name text, description text, visibility text, status text, metadata jsonb,
    origin_type text, origin_id uuid, origin_version int, created_by_actor_id uuid);
CREATE TABLE container.container_policy (id uuid PRIMARY KEY, container_id uuid, maximum_depth int,
    maximum_children int, allowed_child_kinds text[], allow_invitations boolean, default_member_role_code text);
CREATE TABLE container.membership (id uuid PRIMARY KEY, container_id uuid, actor_id uuid, role text, status text,
    joined_at timestamptz, left_at timestamptz, origin_id uuid);
CREATE TABLE container.invitation (id uuid PRIMARY KEY, container_id uuid, type text, code text, role text,
    status text, invited_by_actor_id uuid, invitee_actor_id uuid, expires_at timestamptz,
    assigned_role_codes text[], metadata jsonb);
CREATE TABLE public.container_join_requests (id uuid PRIMARY KEY, container_id uuid, actor_id uuid, status text,
    requested_at timestamptz, decided_at timestamptz, decided_by_actor_id uuid);
CREATE TABLE public.provisioning_container_templates (id uuid PRIMARY KEY, code text, name text,
    container_kind_code text, description text, default_visibility text, maximum_depth int, maximum_children int,
    allowed_child_kinds text[], allow_invitations boolean, default_member_role_code text, capabilities jsonb,
    requires_approval boolean, required_form_id uuid, required_subscription_plan_id uuid, status text,
    created_at timestamptz);
CREATE TABLE public.provisioning_container_template_children (id uuid PRIMARY KEY, parent_template_id uuid,
    child_template_id uuid, "order" int, name_override text);
"""


def ids(n):
    return [uuid.uuid4() for _ in range(n)]


class ImportFromTheOldPlatform(ContainerTestCase):
    def setUp(self):
        super().setUp()
        k_org, k_team, k_bad = ids(3)
        self.org, self.team, self.orphan = ids(3)
        self.person_id, self.left_id = ids(2)
        t_school, t_dept = ids(2)
        self.code = "OLD-INVITE-CODE-123"
        with connection.cursor() as c:
            c.execute(OLD_SCHEMA)
            c.execute("INSERT INTO container.container_kind VALUES (%s,'school','School',NULL,false,true,'{}',"
                      "'{\"maximum_children\": 5}','active'), (%s,'class','Class',%s,false,false,'{school}','{}',"
                      "'active'), (%s,'ghost','Ghost',%s,false,false,'{}','{}','active')",
                      [k_org, k_team, k_org, k_bad, uuid.uuid4()])
            c.execute("INSERT INTO container.container VALUES (%s,%s,NULL,'MLI','Mlimani_High','Mlimani High','',"
                      "'',  'public','active','{}',NULL,NULL,NULL,NULL), (%s,%s,%s,'F1','form-one','Form One','',"
                      "'','private','draft','{}',NULL,NULL,NULL,NULL), (%s,%s,%s,'X','x','Lost','','','private',"
                      "'active','{}',NULL,NULL,NULL,NULL)",
                      [self.org, k_org, self.team, k_team, self.org, self.orphan, k_team, uuid.uuid4()])
            c.execute("INSERT INTO container.container_policy VALUES (%s,%s,3,NULL,'{class}',false,'student')",
                      [uuid.uuid4(), self.org])
            c.execute("INSERT INTO container.membership VALUES (%s,%s,%s,'owner','active',now(),NULL,NULL),"
                      "(%s,%s,%s,'member','left',now(),now(),NULL),(%s,%s,%s,'member','pending',NULL,NULL,NULL)",
                      [uuid.uuid4(), self.org, self.person_id, uuid.uuid4(), self.org, self.left_id, uuid.uuid4(),
                       self.org, uuid.uuid4()])
            c.execute("INSERT INTO container.invitation VALUES (%s,%s,'link',%s,'member','pending',NULL,NULL,"
                      "now() + interval '3 days','{student}','{}')", [uuid.uuid4(), self.org, self.code])
            c.execute("INSERT INTO public.container_join_requests VALUES (%s,%s,%s,'pending',now(),NULL,NULL)",
                      [uuid.uuid4(), self.org, uuid.uuid4()])
            c.execute("INSERT INTO public.provisioning_container_templates VALUES (%s,'school','School','school','',"
                      "'protected',NULL,NULL,'{}',true,'member','[{\"feature_code\": \"core.learning\"}]',true,"
                      "NULL,%s,'active',now()), (%s,'class','Class','class','','private',NULL,NULL,'{}',true,"
                      "'member','[]',false,NULL,NULL,'active',now())",
                      [t_school, uuid.uuid4(), t_dept])
            c.execute("INSERT INTO public.provisioning_container_template_children VALUES (%s,%s,%s,1,'Form One')",
                      [uuid.uuid4(), t_school, t_dept])

    def run_import(self):
        out = io.StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_container_import", database="default", stdout=out)
        return out.getvalue()

    def test_everything_comes_across_with_its_ids(self):
        out = self.run_import()
        self.assertIn("containers: 2", out)
        self.assertIn("skipped kinds", out)  # the kind whose broader kind is unknown
        self.assertIn("skipped containers", out)  # the container whose parent is missing
        self.assertIn("skipped memberships", out)  # the pending membership
        org = Container.objects.get(id=self.org)
        team = Container.objects.get(id=self.team)
        self.assertEqual((org.slug, org.visibility, org.parent_id), ("mlimani-high", "public", None))
        self.assertEqual((list(team.path), team.status), ([self.org, self.team], "suspended"))
        self.assertIsNotNone(org.actor_id)
        self.assertEqual(Kind.objects.get(code="class").parent, "school")
        self.assertEqual(Kind.objects.get(code="school").defaults, {"container.children.max": 5})
        values = dict(SettingValue.objects.filter(container_id=self.org).values_list("key", "value"))
        self.assertEqual((values["container.depth.max"], values["container.children.kinds"],
                          values["container.invitations.open"], values["container.member.roles"]),
                         (3, ["class"], False, ["student"]))
        self.assertEqual(sorted(Membership.objects.values_list("status", flat=True)), ["active", "left"])
        self.assertTrue(api.is_member(self.person_id, self.org))
        self.assertEqual(JoinRequest.objects.count(), 1)
        school = Template.objects.get(code="school")
        self.assertEqual((school.entitlements, sorted(school.requirements), school.needs_approval),
                         (["learning"], ["billing.subscription"], True))
        self.assertEqual(TemplateChild.objects.get().name, "Form One")
        self.assertNotIn(self.code, str(list(Invitation.objects.values())))

    def test_an_old_invitation_code_still_works(self):
        self.run_import()
        p, token = self.person("new@example.com")
        self.grant(p, MEMBER, self.org)
        self.call("container.invitation.accept", {"code": self.code}, token=token, container=self.org)
        self.assertTrue(api.is_member(p.id, self.org))
        with self.assertRaises(Conflict):
            self.call("container.invitation.accept", {"code": self.code}, token=token, container=self.org)

    def test_running_again_changes_nothing(self):
        self.run_import()
        before = (Container.objects.count(), Membership.objects.count(), Invitation.objects.count())
        self.run_import()
        self.assertEqual((Container.objects.count(), Membership.objects.count(), Invitation.objects.count()), before)
