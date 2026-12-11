from django.apps import AppConfig


class GatewayConfig(AppConfig):
    name = "siliconie.gateway"
    label = "siliconie_gateway"
    verbose_name = "Siliconie payment gateway"
    default_auto_field = "django.db.models.BigAutoField"
