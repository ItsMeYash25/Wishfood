from django.apps import AppConfig


class AiConfig(AppConfig):
    name = 'ai'

    def ready(self):
        from . import signals  # noqa: F401  keeps the vector index in sync with Product
