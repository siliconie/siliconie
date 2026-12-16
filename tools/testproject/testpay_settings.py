"""Settings for the test payments package's tests: test payments on payments."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.testpay"]  # noqa: F405
