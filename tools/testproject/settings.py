"""Settings for the framework's own tests. The database connection comes from the standard PG* environment
variables."""
import base64
import os

SECRET_KEY = "tests-only-not-a-secret"
DEBUG = False
USE_TZ = True
TIME_ZONE = "UTC"
INSTALLED_APPS = ["siliconie.kernel", "sample"]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("SILICONIE_TEST_DB", "siliconie"),
        "USER": os.environ.get("PGUSER", ""),
        "PASSWORD": os.environ.get("PGPASSWORD", ""),
        "HOST": os.environ.get("PGHOST", ""),
        "PORT": os.environ.get("PGPORT", ""),
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# A fixed master key that is plainly not secret: these settings are for tests only.
SILICONIE = {
    "events": "relay",
    "master_keys": [base64.urlsafe_b64encode(b"siliconie-tests-only-master-key!").decode()],
}
# The test database role is a superuser, so Postgres skips row-level security for it. The isolation tests switch
# to an ordinary role to prove the policies; this warning is expected here and nowhere else.
SILENCED_SYSTEM_CHECKS = ["siliconie.W001"]
