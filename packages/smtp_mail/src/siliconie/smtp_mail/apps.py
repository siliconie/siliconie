from django.apps import AppConfig


class SMTPmailConfig(AppConfig):
    name = "siliconie.smtp_mail"
    label = "siliconie_smtp_mail"
    verbose_name = "Siliconie smtp mail"
    default_auto_field = "django.db.models.BigAutoField"
