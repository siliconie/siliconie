from django.apps import AppConfig


class S3StoreConfig(AppConfig):
    name = "siliconie.s3_store"
    label = "siliconie_s3_store"
    verbose_name = "Siliconie S3 storage"
    default_auto_field = "django.db.models.BigAutoField"
