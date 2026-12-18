"""Settings for the promotions package's tests: promotions priced into commerce's checkouts."""
from .commerce_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.promotions"]  # noqa: F405
