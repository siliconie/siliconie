"""Settings for the approvals package's tests: approvals on the kernel, identity, container, authority and
notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.approvals"]  # noqa: F405
