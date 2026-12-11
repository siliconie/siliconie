"""Mount under a versioned prefix: ``path("api/v1/", include("siliconie.http.urls"))``."""
from django.urls import path

from .infrastructure.django import files, hook, operation

app_name = "siliconie_http"

urlpatterns = [
    path("hooks/<str:name>", hook, name="hook"),  # before operations: "hooks" is not an audience
    path("files/<str:name>/<str:token>", files, name="files"),
    path("<str:audience>/<str:name>", operation, name="operation"),
]
