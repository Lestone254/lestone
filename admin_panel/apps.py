from django.apps import AppConfig


class AdminPanelConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "admin_panel"
    verbose_name = "Admin panel"

    def ready(self):
        from . import security  # noqa: F401  (connects the sign-in signal handlers)
