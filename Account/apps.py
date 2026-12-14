from django.apps import AppConfig


class AccountConfig(AppConfig):
    name = 'Account'

    def ready(self):
        from . import signals  # noqa: F401
