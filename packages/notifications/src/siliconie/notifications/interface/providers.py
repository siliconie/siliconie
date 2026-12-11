"""For packages that send a channel for notifications: an SMS company, an email service, a push service.

    from siliconie.kernel import plugin
    from siliconie.notifications.interface.providers import NotSetUp, Outgoing, Provider, Sent

    @plugin("bong_sms")
    class BongSms(Provider):
        channel = "sms"
        label = "Bong SMS"
        regions = ("TZ", "KE")

        def ready(self, ctx):
            return bool(ctx.secret(ctx.settings("bong_sms.api_key")))

        def send(self, ctx, to, message: Outgoing) -> Sent:
            ...  # call the service with message.text
            return Sent(provider_id=answer["id"])

List the class in your manifest's ``plugins``. Notifications finds it, offers its channel, and sends through it
in the order the setting ``notifications.routes`` gives (every provider of a channel, in installed order, when
it gives none). With ``receipts = True``, your service's delivery reports go to
``/api/v1/hooks/notifications.<plugin name>`` and reach ``receive``.
"""
from siliconie.kernel import Incoming

from ..application.ports import AddressGone, NotSetUp, Outgoing, Provider, Receipt, Sent

__all__ = ["AddressGone", "Incoming", "NotSetUp", "Outgoing", "Provider", "Receipt", "Sent"]
