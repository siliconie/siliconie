"""Mount under a versioned prefix: ``path("api/v1/", include("siliconie.http.urls"))``."""
from django.urls import path

from .infrastructure.django import operation

app_name = "siliconie_http"

urlpatterns = [
    path("<str:audience>/<str:name>", operation, name="operation"),
]
