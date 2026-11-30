from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from project_apps.accounts.testing import make_user
from project_apps.reservations.models import Reservation, Table
from project_apps.reservations.tasks import complete_past_reservations, send_reservation_confirmation

UserModel = get_user_model()
PASSWORD = 'Tasty-Table-2026'


def make_reservation(table, reservation_date, reservation_time, status='confirmed', **extra):
    reservation = Reservation.objects.create(
        customer_name='Ivan Petrov',
        phone_number='+359888123456',
        date=reservation_date,
        time=reservation_time,
        guests_count=2,
        status=status,
        **extra,
    )
    reservation.tables.add(table)
    return reservation


@patch('project_apps.reservations.models.timezone')
class ReservationActiveQuerySetTests(TestCase):
    # 00:30 makes reservations from the previous evening cross midnight.
    NOW = timezone.make_aware(datetime(2026, 12, 5, 0, 30))

    def setUp(self):
        self.table = Table.objects.create(number=1, capacity=4, location='indoor')

    def assertActive(self, mock_timezone, reservation, expected):
        mock_timezone.localtime.return_value = self.NOW
        self.assertEqual(Reservation.objects.active().filter(pk=reservation.pk).exists(), expected)

    def test_reservation_ending_exactly_now_is_not_active(self, mock_timezone):
        reservation = make_reservation(self.table, date(2026, 12, 4), time(22, 30))
        self.assertActive(mock_timezone, reservation, False)

    def test_reservation_with_one_minute_left_is_active(self, mock_timezone):
        reservation = make_reservation(self.table, date(2026, 12, 4), time(22, 31))
        self.assertActive(mock_timezone, reservation, True)

    def test_reservation_started_before_midnight_is_active_after_midnight(self, mock_timezone):
        reservation = make_reservation(self.table, date(2026, 12, 4), time(23, 45))
        self.assertActive(mock_timezone, reservation, True)

    def test_upcoming_reservation_is_active(self, mock_timezone):
        reservation = make_reservation(self.table, date(2026, 12, 6), time(19, 0))
        self.assertActive(mock_timezone, reservation, True)

    def test_cancelled_upcoming_reservation_is_not_active(self, mock_timezone):
        reservation = make_reservation(self.table, date(2026, 12, 6), time(19, 0), status='cancelled')
        self.assertActive(mock_timezone, reservation, False)


class TableDeletionTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=1, capacity=4, location='indoor')
        tomorrow = timezone.localdate() + timedelta(days=1)
        make_reservation(self.table, tomorrow, time(19, 0))

        admin = UserModel.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.force_login(admin)

    def test_site_delete_keeps_table_with_upcoming_reservation(self):
        response = self.client.post(reverse('table_delete', args=[self.table.pk]))

        self.assertRedirects(response, reverse('table_detail', args=[self.table.pk]))
        self.assertTrue(Table.objects.filter(pk=self.table.pk).exists())

    def test_admin_delete_is_refused_for_table_with_upcoming_reservation(self):
        url = reverse('admin:reservations_table_delete', args=[self.table.pk])

        response = self.client.post(url, {'post': 'yes'})

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Table.objects.filter(pk=self.table.pk).exists())

    def test_admin_bulk_delete_keeps_table_with_upcoming_reservation(self):
        self.client.post(reverse('admin:reservations_table_changelist'), {
            'action': 'delete_selected',
            '_selected_action': [self.table.pk],
            'post': 'yes',
        })

        self.assertTrue(Table.objects.filter(pk=self.table.pk).exists())

    def test_admin_can_delete_table_without_active_reservations(self):
        free_table = Table.objects.create(number=2, capacity=2, location='terrace')
        url = reverse('admin:reservations_table_delete', args=[free_table.pk])

        response = self.client.post(url, {'post': 'yes'})

        self.assertRedirects(response, reverse('admin:reservations_table_changelist'))
        self.assertFalse(Table.objects.filter(pk=free_table.pk).exists())


class ReservationCustomerTests(TestCase):
    def test_deleting_customer_keeps_reservation(self):
        customer = UserModel.objects.create_user('ivan', 'ivan@example.com', PASSWORD)
        table = Table.objects.create(number=1, capacity=4, location='indoor')
        reservation = make_reservation(table, date(2026, 12, 6), time(19, 0), customer=customer)

        customer.delete()

        reservation.refresh_from_db()
        self.assertIsNone(reservation.customer)


class ReservationAccessTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=1, capacity=4, location='indoor')
        self.tomorrow = timezone.localdate() + timedelta(days=1)
        self.customer = make_user('ivan', first_name='Ivan', last_name='Petrov', phone_number='+359888123456')
        self.client.force_login(self.customer)

    def reservation_data(self):
        return {
            'customer_name': 'Ivan Petrov',
            'phone_number': '+359888123456',
            'date': self.tomorrow.isoformat(),
            'time': '19:00',
            'guests_count': 2,
            'tables': [self.table.pk],
        }

    def test_anonymous_user_is_sent_to_login(self):
        self.client.logout()
        url = reverse('reservation_list')

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_customer_form_is_filled_from_their_profile(self):
        response = self.client.get(reverse('reservation_create'))

        initial = response.context['form'].initial
        self.assertEqual((initial['customer_name'], initial['phone_number']), ('Ivan Petrov', '+359888123456'))

    def test_table_checkboxes_are_grouped_under_a_legend(self):
        response = self.client.get(reverse('reservation_create'))

        self.assertContains(response, '<fieldset class="mb-4">')
        self.assertNotContains(response, 'for=""')

    def test_customer_reservation_is_linked_to_them(self):
        response = self.client.post(reverse('reservation_create'), self.reservation_data())

        self.assertRedirects(response, reverse('reservation_list'))
        self.assertEqual(Reservation.objects.get().customer, self.customer)

    def test_staff_reservation_for_a_guest_has_no_customer(self):
        self.client.force_login(make_user('manager', 'Managers'))

        self.client.post(reverse('reservation_create'), self.reservation_data())

        self.assertIsNone(Reservation.objects.get().customer)

    @patch('project_apps.reservations.views.send_reservation_confirmation')
    def test_confirmation_is_queued_only_after_the_booking_is_saved(self, task):
        with self.captureOnCommitCallbacks() as callbacks:
            self.client.post(reverse('reservation_create'), self.reservation_data())

        task.delay.assert_not_called()

        for callback in callbacks:
            callback()

        task.delay.assert_called_once_with(Reservation.objects.get().pk)

    @patch('project_apps.reservations.views.send_reservation_confirmation')
    def test_staff_booking_for_a_guest_queues_no_confirmation(self, task):
        self.client.force_login(make_user('manager', 'Managers'))

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('reservation_create'), self.reservation_data())

        self.assertTrue(Reservation.objects.exists())
        task.delay.assert_not_called()

    def test_customer_sees_only_their_own_reservations(self):
        own_reservation = make_reservation(self.table, self.tomorrow, time(19, 0), customer=self.customer)
        make_reservation(self.table, self.tomorrow, time(12, 0))

        response = self.client.get(reverse('reservation_list'))

        self.assertQuerySetEqual(response.context['reservations'], [own_reservation])

    def test_reservation_of_another_customer_is_not_found(self):
        other = make_reservation(self.table, self.tomorrow, time(19, 0), customer=make_user('maria'))

        for name in ['reservation_detail', 'reservation_update', 'reservation_delete']:
            with self.subTest(name):
                response = self.client.get(reverse(name, args=[other.pk]))
                self.assertEqual(response.status_code, 404)

    def test_only_staff_can_change_the_status(self):
        reservation = make_reservation(self.table, self.tomorrow, time(19, 0), customer=self.customer)
        url = reverse('reservation_update', args=[reservation.pk])

        customer_form = self.client.get(url).context['form']
        self.client.force_login(make_user('manager', 'Managers'))
        manager_form = self.client.get(url).context['form']

        self.assertNotIn('status', customer_form.fields)
        self.assertIn('status', manager_form.fields)

    def test_customer_cannot_add_a_table(self):
        response = self.client.get(reverse('table_create'))

        self.assertEqual(response.status_code, 403)


class ReservationConfirmationEmailTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=4, capacity=4, location='terrace')

    def test_customer_gets_the_booking_details(self):
        customer = make_user('ivan', first_name='Ivan', last_name='Petrov')
        reservation = make_reservation(self.table, date(2026, 12, 6), time(19, 0), customer=customer)

        send_reservation_confirmation(reservation.pk)

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['ivan@example.com'])
        self.assertIn('Hello Ivan Petrov', email.body)
        self.assertIn('2 guests on 06.12.2026 at 19:00', email.body)
        self.assertIn('Table 4', email.body)

    def test_guest_booking_gets_no_email(self):
        reservation = make_reservation(self.table, date(2026, 12, 6), time(19, 0))

        send_reservation_confirmation(reservation.pk)

        self.assertEqual(mail.outbox, [])

    def test_deleted_reservation_gets_no_email(self):
        reservation = make_reservation(self.table, date(2026, 12, 6), time(19, 0), customer=make_user('ivan'))
        reservation_id = reservation.pk
        reservation.delete()

        send_reservation_confirmation(reservation_id)

        self.assertEqual(mail.outbox, [])


@patch('project_apps.reservations.models.timezone')
class CompletePastReservationsTests(TestCase):
    NOW = timezone.make_aware(datetime(2026, 12, 5, 0, 30))

    def test_only_finished_confirmed_reservations_are_completed(self, mock_timezone):
        mock_timezone.localtime.return_value = self.NOW
        table = Table.objects.create(number=1, capacity=4, location='indoor')
        finished = make_reservation(table, date(2026, 12, 4), time(22, 30))
        running = make_reservation(table, date(2026, 12, 4), time(23, 45))
        upcoming = make_reservation(table, date(2026, 12, 6), time(19, 0))
        cancelled = make_reservation(table, date(2026, 12, 3), time(19, 0), status='cancelled')

        completed_count = complete_past_reservations()

        self.assertEqual(completed_count, 1)
        self.assertEqual(dict(Reservation.objects.values_list('pk', 'status')), {
            finished.pk: 'completed',
            running.pk: 'confirmed',
            upcoming.pk: 'confirmed',
            cancelled.pk: 'cancelled',
        })
