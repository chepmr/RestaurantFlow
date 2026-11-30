from decimal import Decimal
from io import StringIO
from unittest.mock import Mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.template import Context, Template
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import path, reverse
from kombu.exceptions import OperationalError

from project_apps.accounts.testing import make_user
from project_apps.common.background import enqueue_on_commit
from project_apps.common.management.commands.create_demo_data import DEMO_PASSWORD
from project_apps.common.templatetags.restaurant_tags import euro, stars
from project_apps.menu.models import Dish
from project_apps.orders.models import Order
from project_apps.reservations.models import Reservation, Table


def failing_view(request):
    raise RuntimeError('Simulated server error')


# Used as ROOT_URLCONF by the 500 page test only.
urlpatterns = [
    path('failing/', failing_view),
]


class FilterTests(SimpleTestCase):
    def test_euro_shows_two_decimals_and_the_currency(self):
        for amount, expected in [(Decimal('7.5'), '7.50 €'), (Decimal('18.80'), '18.80 €'), (0, '0.00 €')]:
            with self.subTest(amount=amount):
                self.assertEqual(euro(amount), expected)

    def test_stars_fill_one_star_per_rating_point(self):
        for rating, expected in [(1, '★☆☆☆☆'), (4, '★★★★☆'), (5, '★★★★★')]:
            with self.subTest(rating=rating):
                self.assertEqual(stars(rating), expected)


class StatusBadgeTests(SimpleTestCase):
    def render(self, obj):
        return Template('{% load restaurant_tags %}{% status_badge obj %}').render(Context({'obj': obj}))

    def test_order_status_badge(self):
        html = self.render(Order(status=Order.Status.PREPARING))

        self.assertInHTML('<span class="badge bg-info text-dark">Preparing</span>', html)

    def test_reservation_status_badge(self):
        html = self.render(Reservation(status='cancelled'))

        self.assertInHTML('<span class="badge bg-danger">Cancelled</span>', html)

    def test_finished_statuses_are_grey(self):
        for obj, label in [(Order(status=Order.Status.SERVED), 'Served'), (Reservation(status='completed'), 'Completed')]:
            with self.subTest(label):
                self.assertInHTML(f'<span class="badge bg-secondary">{label}</span>', self.render(obj))


class ErrorPageTests(TestCase):
    def test_unknown_page_uses_the_404_page(self):
        response = self.client.get('/no-such-page/')

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')

    def test_missing_permission_uses_the_403_page(self):
        self.client.force_login(make_user('ivan'))

        response = self.client.get(reverse('dish_create'))

        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, '403.html')

    @override_settings(ROOT_URLCONF=__name__)
    def test_server_error_uses_the_500_page(self):
        self.client.raise_request_exception = False

        with self.assertLogs('django.request', 'ERROR'):
            response = self.client.get('/failing/')

        self.assertEqual(response.status_code, 500)
        self.assertTemplateUsed(response, '500.html')


class EnqueueOnCommitTests(TestCase):
    def test_broker_failure_is_logged_and_does_not_break_the_request(self):
        task = Mock()
        task.name = 'demo.task'
        task.delay.side_effect = OperationalError('Error 10061 connecting to localhost:6379.')

        with self.assertLogs('project_apps.common.background', 'ERROR') as logs:
            with self.captureOnCommitCallbacks(execute=True):
                enqueue_on_commit(task, 7)

        task.delay.assert_called_once_with(7)
        self.assertIn('Could not queue demo.task(7,)', logs.output[0])


class CreateDemoDataTests(TestCase):
    def run_command(self):
        call_command('create_demo_data', stdout=StringIO())

    def test_creates_one_account_per_role_that_can_sign_in(self):
        self.run_command()

        for username, group in [('demo_manager', 'Managers'), ('demo_waiter', 'Waiters'), ('demo_customer', None)]:
            with self.subTest(username):
                user = get_user_model().objects.get(username=username)
                self.assertEqual(list(user.groups.values_list('name', flat=True)), [group] if group else [])
                self.assertTrue(self.client.login(username=username, password=DEMO_PASSWORD))
                self.assertEqual(user.is_staff, group == 'Managers')

    def test_demo_manager_can_manage_allergens_in_the_admin(self):
        self.run_command()
        self.client.login(username='demo_manager', password=DEMO_PASSWORD)

        allergens = self.client.get(reverse('admin:menu_allergen_changelist'))
        users = self.client.get(reverse('admin:accounts_appuser_changelist'))

        self.assertEqual(allergens.status_code, 200)
        self.assertEqual(users.status_code, 403)

    def test_creates_menu_tables_and_customer_bookings(self):
        self.run_command()

        customer = get_user_model().objects.get(username='demo_customer')
        self.assertEqual(Table.objects.count(), 6)
        self.assertEqual(Dish.objects.count(), 11)
        self.assertEqual(
            sorted(Dish.objects.get(name='Banitsa').allergens.values_list('name', flat=True)),
            ['Eggs', 'Gluten', 'Milk'],
        )
        self.assertTrue(customer.reservations.active().exists())
        self.assertEqual(customer.orders.get().total_price, Decimal('30.90'))

    def test_running_again_adds_nothing_and_keeps_changes(self):
        self.run_command()
        Dish.objects.filter(name='Tarator').update(price=Decimal('4.00'))

        self.run_command()

        self.assertEqual(get_user_model().objects.count(), 3)
        self.assertEqual(Table.objects.count(), 6)
        self.assertEqual(Dish.objects.count(), 11)
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(Dish.objects.get(name='Tarator').price, Decimal('4.00'))

    def test_existing_user_with_a_demo_name_is_left_alone(self):
        existing = make_user('demo_manager')

        self.run_command()

        existing.refresh_from_db()
        self.assertFalse(existing.groups.exists())
        self.assertFalse(self.client.login(username='demo_manager', password=DEMO_PASSWORD))
