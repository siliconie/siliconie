"""Settings for the versions package's tests: versions, with storage for its files."""
from .storage_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.versions"]  # noqa: F405
