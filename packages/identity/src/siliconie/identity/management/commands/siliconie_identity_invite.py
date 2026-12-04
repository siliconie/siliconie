from django.core.management.base import BaseCommand, CommandError

from siliconie.kernel import Invalid
from siliconie.kernel.isolation import system_context

from ...application.invite import invite


class Command(BaseCommand):
    help = ("Invite a person by email: create them if needed and send a one-time sign-in code. It never takes or "
            "prints a password or a code. Use it for the first administrator; authority grants the role.")

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", default="")

    def handle(self, *args, email, name, **options):
        try:
            with system_context() as ctx:
                person, created, challenge = invite(ctx, email, name)
        except Invalid:
            raise CommandError("that is not an email address") from None
        self.stdout.write(f"{'created' if created else 'found'} person {person}; a sign-in code was sent to "
                          f"the address. Sign in with identity.sign_in.prove and challenge {challenge}.")
