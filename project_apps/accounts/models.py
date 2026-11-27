from django.contrib.auth.models import AbstractUser
from django.core.validators import FileExtensionValidator
from django.db import models

from project_apps.accounts.validators import validate_avatar_size
from project_apps.reservations.validators import validate_phone_number


class AppUser(AbstractUser):
    email = models.EmailField(
        unique=True,
        error_messages={'unique': 'An account with this email already exists.'},
    )
    phone_number = models.CharField(max_length=20, blank=True, validators=[validate_phone_number])
    avatar = models.ImageField(
        upload_to='avatars/',
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp']),
            validate_avatar_size,
        ],
    )

    @property
    def display_name(self):
        return self.get_full_name() or self.username
