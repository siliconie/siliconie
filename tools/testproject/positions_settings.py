"""Settings for the positions package's tests: positions on the kernel, identity, container and authority."""
from .authority_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions"]  # noqa: F405
