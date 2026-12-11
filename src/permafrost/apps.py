from django.apps import AppConfig


class PermafrostConfig(AppConfig):
    name = "permafrost"
    default_auto_field = "django.db.models.AutoField"

    def ready(self):
        from . import checks  # noqa: F401
