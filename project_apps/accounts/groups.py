from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.db import DEFAULT_DB_ALIAS

# Permission codenames per group, keyed by app label.
GROUP_PERMISSIONS = {
    'Managers': {
        'reservations': [
            'add_table', 'change_table', 'delete_table', 'view_table',
            'add_reservation', 'change_reservation', 'delete_reservation', 'view_reservation',
        ],
        'menu': [
            'add_dish', 'change_dish', 'delete_dish', 'view_dish',
            'add_allergen', 'change_allergen', 'delete_allergen', 'view_allergen',
        ],
        'orders': ['add_order', 'change_order', 'delete_order', 'view_order'],
        'reviews': ['view_review', 'delete_review'],
    },
    'Waiters': {
        'reservations': ['view_table', 'view_reservation'],
        'menu': ['view_dish', 'view_allergen'],
        'orders': ['view_order', 'change_order'],
    },
}


def setup_groups(sender, apps=global_apps, using=DEFAULT_DB_ALIAS, **kwargs):
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')

    # post_migrate is sent once per app in INSTALLED_APPS order, so the
    # permissions of apps listed after this one may not exist yet.
    for app_label in {label for perms in GROUP_PERMISSIONS.values() for label in perms}:
        create_permissions(global_apps.get_app_config(app_label), verbosity=0, using=using, apps=apps)

    for group_name, app_permissions in GROUP_PERMISSIONS.items():
        group, _ = Group.objects.using(using).get_or_create(name=group_name)

        for app_label, codenames in app_permissions.items():
            permissions = Permission.objects.using(using).filter(
                content_type__app_label=app_label,
                codename__in=codenames,
            )
            # add() keeps permissions an administrator granted manually.
            group.permissions.add(*permissions)
