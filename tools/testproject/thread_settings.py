"""Settings for the thread package's tests: thread on engagement, storage, local disk and notifications."""
from .engagement_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.form", "siliconie.thread"]  # noqa: F405  form: answers as subjects
