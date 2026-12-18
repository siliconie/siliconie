"""Settings for the analytics package's tests: purchases from commerce, likes and saves from engagement, and
surfacing's feeds asking analytics what to show."""
from .commerce_settings import *  # noqa: F401,F403

INSTALLED_APPS = list(dict.fromkeys([*INSTALLED_APPS, "siliconie.engagement", "siliconie.surfacing",  # noqa: F405
                                     "siliconie.analytics"]))
