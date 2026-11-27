from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = 'project_apps.accounts'

    def ready(self):
        from project_apps.accounts.groups import setup_groups

        post_migrate.connect(setup_groups, sender=self)
