from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

PASSWORD = 'Tasty-Table-2026'


def make_user(username, group=None, **fields):
    user = get_user_model().objects.create_user(username, f'{username}@example.com', PASSWORD, **fields)

    if group:
        user.groups.add(Group.objects.get(name=group))

    return user
