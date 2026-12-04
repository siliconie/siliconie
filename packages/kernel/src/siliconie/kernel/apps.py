from django.apps import AppConfig


class KernelConfig(AppConfig):
    name = "siliconie.kernel"
    label = "siliconie_kernel"
    verbose_name = "Siliconie kernel"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from .packages import load_installed

        load_installed()
