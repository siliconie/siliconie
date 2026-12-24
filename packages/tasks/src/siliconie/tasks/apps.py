from django.apps import AppConfig


class TasksConfig(AppConfig):
    name = "siliconie.tasks"
    label = "siliconie_tasks"
    verbose_name = "Siliconie tasks"
    default_auto_field = "django.db.models.BigAutoField"
