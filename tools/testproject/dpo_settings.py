"""Settings for the DPO package's tests: DPO on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.dpo"]  # noqa: F405
