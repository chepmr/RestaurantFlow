from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('menu', '0002_allergen_dish_allergens'),
        ('orders', '0003_orderitem'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='order',
            name='dishes',
        ),
        migrations.AddField(
            model_name='order',
            name='dishes',
            field=models.ManyToManyField(related_name='orders', through='orders.OrderItem', to='menu.dish'),
        ),
    ]
