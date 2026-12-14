"""Settings for the gateway package's tests: the gateway on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.gateway"]  # noqa: F405
INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.service"]  # noqa: F405  gateway's clients are service accounts
