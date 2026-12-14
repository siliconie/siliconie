from django.apps import AppConfig


class ServiceConfig(AppConfig):
    name = "siliconie.service"
    label = "siliconie_service"
    verbose_name = "Siliconie service"
    default_auto_field = "django.db.models.BigAutoField"
