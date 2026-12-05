"""Notifications' events. They carry ids and the type, never what a notification says."""
from uuid import UUID

from siliconie.kernel import event


@event("notifications.notification.released")
class NotificationReleased:
    notification: UUID
    recipient: UUID
    type: str


ALL = [NotificationReleased]
