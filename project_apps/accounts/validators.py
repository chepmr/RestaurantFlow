from django.core.exceptions import ValidationError

AVATAR_MAX_SIZE_MB = 2


def validate_avatar_size(value):
    if value.size > AVATAR_MAX_SIZE_MB * 1024 * 1024:
        raise ValidationError(f'The avatar must be smaller than {AVATAR_MAX_SIZE_MB} MB.')
