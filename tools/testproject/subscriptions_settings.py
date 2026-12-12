"""Settings for the subscriptions package's tests: subscriptions on payments, PayLink and notifications."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.storage", "siliconie.form", "siliconie.paylink",  # noqa: F405
                  "siliconie.notifications", "siliconie.subscriptions"]
