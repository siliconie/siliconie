"""Settings for the SonicPesa package's tests: SonicPesa on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.sonicpesa"]  # noqa: F405
