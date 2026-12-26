"""Settings for the insurance package's tests: with notifications, patients, visits and billing."""
from .visits_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.payments", "siliconie.storage", "siliconie.form",  # noqa: F405
                  "siliconie.paylink", "siliconie.billing", "siliconie.insurance"]
