"""Django finds notifications' models here; they live in the infrastructure layer."""
from .infrastructure.models import Device, Dispatch, Notification, Preference  # noqa: F401
