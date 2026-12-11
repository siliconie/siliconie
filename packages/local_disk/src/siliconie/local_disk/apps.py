from django.apps import AppConfig


class LocalDiskConfig(AppConfig):
    name = "siliconie.local_disk"
    label = "siliconie_local_disk"
    verbose_name = "Siliconie local disk storage"
    default_auto_field = "django.db.models.BigAutoField"
