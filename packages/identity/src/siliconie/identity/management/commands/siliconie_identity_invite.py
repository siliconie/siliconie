from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from siliconie.kernel import Address
from siliconie.kernel.delivery import send
from siliconie.kernel.isolation import system_context


class Command(BaseCommand):
    help = ("Invite a person by email: create them if needed and send a one-time sign-in code. It never takes or "
            "prints a password or a code. Use it for the first administrator; authority grants the role.")

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", default="")

    def handle(self, *args, email, name, **options):
        from siliconie.identity import challenges
        from siliconie.identity.crypto import keyed_hash, new_code
        from siliconie.identity.identifiers import normalise
        from siliconie.identity.models import Identifier, Person
        from siliconie.kernel import Invalid

        try:
            kind, value = normalise(email)
        except Invalid:
            raise CommandError("that is not an email address") from None
        if kind != "email":
            raise CommandError("that is not an email address")
        with system_context() as ctx:
            now = timezone.now()
            ident = Identifier.objects.select_related("person").filter(value=value).first()
            if ident is None:
                person = Person.objects.create(display_name=name, created_at=now)
                ident = Identifier.objects.create(person=person, kind="email", value=value, verified_at=now,
                                                  created_at=now)
                created = True
            else:
                person, created = ident.person, False
                if ident.verified_at is None:
                    ident.verified_at = now
                    ident.save(update_fields=["verified_at"])
            ch = challenges.new(ctx, "sign_in", "email_code", person=person, identifier=ident)
            code = new_code()
            ch.code_hash = keyed_hash(f"code|{ch.id}", code)
            ch.save(update_fields=["code_hash"])
            minutes = int(ctx.settings("identity.code.lifetime")) // 60
            send(ctx, Address("email", value), "identity.invite", {"code": code, "minutes": minutes},
                 sensitive=True)
        self.stdout.write(f"{'created' if created else 'found'} person {person.id}; a sign-in code was sent to "
                          f"the address. Sign in with identity.sign_in.prove and challenge {ch.id}.")
