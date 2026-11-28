import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


def copy_dishes_to_items(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    OrderItem = apps.get_model('orders', 'OrderItem')
    links = Order.dishes.through.objects.select_related('dish')

    OrderItem.objects.bulk_create(
        OrderItem(order_id=link.order_id, dish_id=link.dish_id, quantity=1, unit_price=link.dish.price)
        for link in links
    )


def copy_items_to_dishes(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    OrderItem = apps.get_model('orders', 'OrderItem')
    Link = Order.dishes.through

    Link.objects.bulk_create(
        Link(order_id=item.order_id, dish_id=item.dish_id)
        for item in OrderItem.objects.all()
    )


class Migration(migrations.Migration):
    # Django cannot add a through model to an existing many-to-many field, so
    # the links are copied into OrderItem here and the field is replaced in 0004.

    dependencies = [
        ('menu', '0002_allergen_dish_allergens'),
        ('orders', '0002_order_customer'),
    ]

    operations = [
        migrations.CreateModel(
            name='OrderItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('quantity', models.PositiveSmallIntegerField(default=1, validators=[django.core.validators.MinValueValidator(1)])),
                ('unit_price', models.DecimalField(decimal_places=2, max_digits=10)),
                ('dish', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='order_items', to='menu.dish')),
                ('order', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='orders.order')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('order', 'dish'), name='unique_dish_per_order', violation_error_message='This dish is already in the order.')],
            },
        ),
        migrations.RunPython(copy_dishes_to_items, copy_items_to_dishes),
    ]
