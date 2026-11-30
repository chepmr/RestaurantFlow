from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from project_apps.menu.models import Allergen, Dish
from project_apps.orders.models import Order, OrderItem
from project_apps.reservations.models import Reservation, Table

# Published in the README so graders can sign in with every role.
DEMO_PASSWORD = 'Demo-Table-2026'

DEMO_USERS = [
    # username, group, first name, last name
    ('demo_manager', 'Managers', 'Maria', 'Ivanova'),
    ('demo_waiter', 'Waiters', 'Georgi', 'Petrov'),
    ('demo_customer', None, 'Elena', 'Dimitrova'),
]

TABLES = [
    # number, capacity, location
    (1, 2, 'indoor'),
    (2, 4, 'indoor'),
    (3, 6, 'indoor'),
    (4, 4, 'terrace'),
    (5, 2, 'terrace'),
    (6, 8, 'garden'),
]

DISHES = [
    # name, category, price, allergens, description
    ('Shopska Salad', 'starter', '7.50', ['Milk'], 'Tomatoes, cucumbers, peppers and grated white cheese.'),
    ('Tarator', 'starter', '3.80', ['Milk', 'Nuts'], 'Cold yoghurt soup with cucumber, dill and walnuts.'),
    ('Banitsa', 'starter', '4.50', ['Gluten', 'Milk', 'Eggs'], 'Filo pastry baked with eggs and white cheese.'),
    ('Kavarma', 'main_dish', '12.90', [], 'Pork and vegetables slow-cooked in a clay pot.'),
    ('Kebapche', 'main_dish', '9.50', [], 'Three grilled minced-meat rolls with fries.'),
    ('Moussaka', 'main_dish', '10.80', ['Milk', 'Eggs'], 'Baked potatoes and minced meat with a yoghurt topping.'),
    ('Garash Cake', 'dessert', '6.00', ['Nuts', 'Eggs'], 'Walnut sponge layers with chocolate cream.'),
    ('Baklava', 'dessert', '5.20', ['Gluten', 'Nuts'], 'Filo layers with walnuts and syrup.'),
    ('Ayran', 'drink', '2.20', ['Milk'], 'Chilled salted yoghurt drink.'),
    ('Boza', 'drink', '2.00', ['Gluten'], 'Traditional fermented grain drink.'),
    ('Lemonade', 'drink', '3.50', [], 'Fresh lemons, mint and sparkling water.'),
]


class Command(BaseCommand):
    help = (
        'Adds demo tables, dishes and one account per role (Manager, Waiter, Customer). '
        'Running it again adds only what is missing and never changes existing records.'
    )

    @transaction.atomic
    def handle(self, *args, **options):
        users = self.create_users()
        tables = self.create_tables()
        dishes = self.create_dishes()
        self.create_customer_bookings(users['demo_customer'], tables, dishes)

        self.stdout.write(self.style.SUCCESS(
            f'Demo data ready. Sign in as {", ".join(users)} with the password from the README.'
        ))

    def create_users(self):
        user_model = get_user_model()
        users = {}

        for username, group_name, first_name, last_name in DEMO_USERS:
            user = user_model.objects.filter(username=username).first()

            if user is None:
                user = user_model.objects.create_user(
                    username,
                    f'{username}@example.com',
                    DEMO_PASSWORD,
                    first_name=first_name,
                    last_name=last_name,
                    # Allergens are managed only in the admin site, which needs staff status.
                    is_staff=group_name == 'Managers',
                )

                if group_name:
                    user.groups.add(Group.objects.get(name=group_name))

                self.stdout.write(f'Created user {username}')

            users[username] = user

        return users

    def create_tables(self):
        tables = {}

        for number, capacity, location in TABLES:
            tables[number], created = Table.objects.get_or_create(
                number=number,
                defaults={'capacity': capacity, 'location': location},
            )

            if created:
                self.stdout.write(f'Created table {number}')

        return tables

    def create_dishes(self):
        dishes = {}

        for name, category, price, allergen_names, description in DISHES:
            dish, created = Dish.objects.get_or_create(
                name=name,
                defaults={'category': category, 'price': Decimal(price), 'description': description},
            )

            if created:
                for allergen_name in allergen_names:
                    allergen, _ = Allergen.objects.get_or_create(name=allergen_name)
                    dish.allergens.add(allergen)

                self.stdout.write(f'Created dish {name}')

            dishes[name] = dish

        return dishes

    def create_customer_bookings(self, customer, tables, dishes):
        # One upcoming reservation and one pending order give the customer pages
        # and the kitchen board something to show.
        if not customer.reservations.exists():
            reservation = Reservation.objects.create(
                customer=customer,
                customer_name=customer.get_full_name(),
                phone_number='+359888123456',
                date=timezone.localdate() + timedelta(days=1),
                time=time(19, 0),
                guests_count=2,
            )
            reservation.tables.add(tables[1])
            self.stdout.write('Created a reservation for demo_customer')

        if not customer.orders.exists():
            order = Order.objects.create(table=tables[2], customer=customer)

            for name, quantity in [('Shopska Salad', 1), ('Kebapche', 2), ('Ayran', 2)]:
                dish = dishes[name]
                OrderItem.objects.create(order=order, dish=dish, quantity=quantity, unit_price=dish.price)

            self.stdout.write('Created an order for demo_customer')
