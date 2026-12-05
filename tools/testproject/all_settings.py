"""Every framework package installed together: for tools that look at the whole framework."""
from .authority_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.http"]  # noqa: F405
