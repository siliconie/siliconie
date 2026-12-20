"""Settings for the contracts package's tests: contracts beside tender, whose awards it picks up."""
from .tender_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.payments", "siliconie.form",  # noqa: F405
                  "siliconie.paylink", "siliconie.billing", "siliconie.contracts"]  # noqa: F405
