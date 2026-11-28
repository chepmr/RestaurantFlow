from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.core.validators import MinValueValidator
from django.utils import timezone
from project_apps.reservations.validators import validate_phone_number


class Table(models.Model):
    LOCATION_CHOICES = [
        ('indoor', 'Indoor'),
        ('terrace', 'Terrace'),
        ('garden', 'Garden'),
    ]

    number = models.PositiveSmallIntegerField(unique=True, validators=[MinValueValidator(1)])
    capacity = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    location = models.CharField(max_length=20, choices=LOCATION_CHOICES)
    in_service = models.BooleanField(default=True)

    def __str__(self):
        return f"Table {self.number}"


class ReservationQuerySet(models.QuerySet):
    def active(self):
        # A reservation lasts 2 hours, so it has not ended yet exactly when it
        # started after (now - 2 hours). date and time hold local wall-clock values.
        cutoff = timezone.localtime() - timedelta(hours=2)

        return self.filter(
            Q(date__gt=cutoff.date()) | Q(date=cutoff.date(), time__gt=cutoff.time()),
            status='confirmed',
        )


class Reservation(models.Model):
    STATUS_CHOICES = [
        ('confirmed', 'Confirmed'),
        ('cancelled', 'Cancelled'),
        ('completed', 'Completed'),
    ]

    # Optional: staff also book phone and walk-in guests who have no account.
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reservations',
    )
    customer_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20, validators=[validate_phone_number])
    date = models.DateField()
    time = models.TimeField()
    guests_count = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    tables = models.ManyToManyField(Table, related_name='reservations')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='confirmed')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ReservationQuerySet.as_manager()

    def __str__(self):
        return f"{self.customer_name} - {self.date} {self.time}"