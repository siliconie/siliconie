"""Settings for the proposals package's tests: proposals on versions and merging, with approvals for sign-offs, thread
for talking and notifications for telling people."""
from .engagement_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.thread", "siliconie.approvals",  # noqa: F405
                  "siliconie.versions", "siliconie.merging", "siliconie.proposals"]
