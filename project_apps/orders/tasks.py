from celery import shared_task
from django.core.mail import send_mail

from project_apps.orders.models import Order


# smtplib errors and network failures are all OSError subclasses.
@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def notify_order_ready(order_id):
    order = Order.objects.select_related('customer', 'table').filter(pk=order_id).first()

    # Deleted, taken for a guest without an account, or already served before the worker ran.
    if order is None or order.customer is None or order.status != Order.Status.READY:
        return

    send_mail(
        f'Your order #{order.pk} is ready',
        f'Hello {order.customer.display_name},\n\n'
        f'Your order #{order.pk} for {order.table} is ready and on its way.\n\n'
        'Enjoy your meal,\nRestaurantFlow',
        None,
        [order.customer.email],
    )
