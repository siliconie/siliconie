"""Settings for the contacts package's tests: contacts on the kernel, identity, container and authority."""
from .authority_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.contacts"]  # noqa: F405
