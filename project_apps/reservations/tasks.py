from celery import shared_task
from django.core.mail import send_mail

from project_apps.reservations.models import Reservation


# smtplib errors and network failures are all OSError subclasses.
@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def send_reservation_confirmation(reservation_id):
    reservation = Reservation.objects.select_related('customer').filter(pk=reservation_id).first()

    # Deleted before the worker ran, or booked by staff for a guest without an account.
    if reservation is None or reservation.customer is None:
        return

    tables = ', '.join(str(table) for table in reservation.tables.order_by('number'))
    guests = f"{reservation.guests_count} guest{'s' if reservation.guests_count != 1 else ''}"

    send_mail(
        'Your RestaurantFlow reservation',
        f'Hello {reservation.customer.display_name},\n\n'
        f'Your reservation for {guests} on {reservation.date:%d.%m.%Y} '
        f'at {reservation.time:%H:%M} under the name {reservation.customer_name} is confirmed.\n'
        f'{tables}\n\n'
        'See you soon,\nRestaurantFlow',
        None,
        [reservation.customer.email],
    )


@shared_task
def complete_past_reservations():
    """Marks confirmed reservations whose 2-hour slot has ended as completed."""
    finished = Reservation.objects.filter(status='confirmed').exclude(
        pk__in=Reservation.objects.active().values('pk'),
    )

    return finished.update(status='completed')
