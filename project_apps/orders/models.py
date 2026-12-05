from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from project_apps.common.background import enqueue_on_commit


class Order(models.Model):
    # Declared in the order the kitchen moves an order through them.
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PREPARING = 'preparing', 'Preparing'
        READY = 'ready', 'Ready'
        SERVED = 'served', 'Served'

    table = models.ForeignKey('reservations.Table',on_delete=models.PROTECT,related_name='orders')
    # Optional: guests can order without an account.
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders',
    )
    dishes = models.ManyToManyField('menu.Dish', through='OrderItem', related_name='orders')
    status = models.CharField(max_length=20,choices=Status.choices,default=Status.PENDING)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Order #{self.pk} - Table {self.table.number}'

    @property
    def total_price(self):
        return sum((item.line_total for item in self.items.all()), Decimal('0.00'))

    @property
    def next_status(self):
        """The status after the current one, or None once the order is served."""
        statuses = list(self.Status)
        position = statuses.index(self.status)

        return statuses[position + 1] if position + 1 < len(statuses) else None

    def advance(self, shown_status):
        """
        Moves the order to its next status and returns True, but only while it
        still has shown_status, so a second request from a stale screen cannot
        move it on by an extra step.
        """
        next_status = self.next_status

        if next_status is None:
            return False

        updated = Order.objects.filter(pk=self.pk, status=shown_status).update(status=next_status)

        if updated:
            self.status = next_status
            self.queue_ready_email()

        return bool(updated)

    def queue_ready_email(self):
        """Queues the "order ready" email when a customer's order is Ready."""
        if self.status == Order.Status.READY and self.customer_id:
            # Imported here because the tasks module imports this one.
            from project_apps.orders.tasks import notify_order_ready

            enqueue_on_commit(notify_order_ready, self.pk)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    dish = models.ForeignKey('menu.Dish', on_delete=models.PROTECT, related_name='order_items')
    quantity = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    # Copied from the dish when it is added, so later menu price changes do not alter existing orders.
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['order', 'dish'],
                name='unique_dish_per_order',
                violation_error_message='This dish is already in the order.',
            ),
        ]

    def __str__(self):
        return f'{self.quantity} x {self.dish}'

    @property
    def line_total(self):
        return self.quantity * self.unit_price
