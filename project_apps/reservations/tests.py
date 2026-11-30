from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from project_apps.accounts.testing import make_user
from project_apps.orders.models import Order
from project_apps.reservations.forms import ReservationForm, ReservationUpdateForm, TableForm
from project_apps.reservations.models import Reservation, Table
from project_apps.reservations.tasks import complete_past_reservations, send_reservation_confirmation

UserModel = get_user_model()
PASSWORD = 'Tasty-Table-2026'


def make_reservation(table, reservation_date, reservation_time, status='confirmed', guests_count=2, **extra):
    reservation = Reservation.objects.create(
        customer_name='Ivan Petrov',
        phone_number='+359888123456',
        date=reservation_date,
        time=reservation_time,
        guests_count=guests_count,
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


class TableCapacityFormTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=1, capacity=4, location='indoor')
        self.tomorrow = timezone.localdate() + timedelta(days=1)

    def form(self, capacity):
        return TableForm({'number': 1, 'capacity': capacity, 'location': 'indoor', 'in_service': True}, instance=self.table)

    def test_capacity_cannot_drop_below_an_upcoming_booking(self):
        make_reservation(self.table, self.tomorrow, time(19, 0), guests_count=4)

        form = self.form(3)

        self.assertEqual(form.errors['capacity'], ['The new capacity is too small for an active or upcoming reservation.'])

    def test_other_tables_of_the_booking_count_towards_the_seats(self):
        second_table = Table.objects.create(number=2, capacity=2, location='indoor')
        reservation = make_reservation(self.table, self.tomorrow, time(19, 0), guests_count=5)
        reservation.tables.add(second_table)

        self.assertTrue(self.form(3).is_valid())

    def test_past_and_cancelled_bookings_do_not_limit_the_capacity(self):
        make_reservation(self.table, timezone.localdate() - timedelta(days=1), time(19, 0), guests_count=4)
        make_reservation(self.table, self.tomorrow, time(19, 0), status='cancelled', guests_count=4)

        self.assertTrue(self.form(1).is_valid())


class TablePageTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=1, capacity=4, location='indoor')
        self.client.force_login(make_user('manager', 'Managers'))

    def test_taking_a_booked_table_out_of_service_warns_but_saves(self):
        make_reservation(self.table, timezone.localdate() + timedelta(days=1), time(19, 0))

        response = self.client.post(
            reverse('table_update', args=[self.table.pk]),
            {'number': 1, 'capacity': 4, 'location': 'indoor'},
            follow=True,
        )

        self.assertContains(response, 'This table has active or upcoming reservations.')
        self.table.refresh_from_db()
        self.assertFalse(self.table.in_service)

    def test_table_with_orders_cannot_be_deleted(self):
        Order.objects.create(table=self.table)

        page = self.client.get(reverse('table_delete', args=[self.table.pk]))
        response = self.client.post(reverse('table_delete', args=[self.table.pk]))

        self.assertTrue(page.context['has_orders'])
        self.assertRedirects(response, reverse('table_detail', args=[self.table.pk]))
        self.assertTrue(Table.objects.filter(pk=self.table.pk).exists())


class ReservationFormTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=1, capacity=4, location='indoor')
        self.day = timezone.localdate() + timedelta(days=2)

    def data(self, **fields):
        return {
            'customer_name': 'Ivan Petrov',
            'phone_number': '+359888123456',
            'date': self.day.isoformat(),
            'time': '19:00',
            'guests_count': 2,
            'tables': [self.table.pk],
            **fields,
        }

    def test_valid_booking(self):
        self.assertTrue(ReservationForm(self.data()).is_valid())

    def test_name_needs_a_first_and_last_name_of_letters(self):
        cases = {
            'Ivan': 'Enter your first and last name separated by one space.',
            'Ivan  Petrov': 'Enter your first and last name separated by one space.',
            'I Petrov': 'First and last name must contain at least 2 letters each.',
            'Ivan P3trov': 'Name must contain only letters.',
        }

        for name, message in cases.items():
            with self.subTest(name):
                form = ReservationForm(self.data(customer_name=name))
                self.assertEqual(form.errors['customer_name'], [message])

    def test_booking_cannot_be_in_the_past(self):
        yesterday = timezone.localdate() - timedelta(days=1)

        form = ReservationForm(self.data(date=yesterday.isoformat()))

        self.assertEqual(form.errors['date'], ['Reservation cannot be in the past.'])

    def test_tables_need_enough_seats(self):
        form = ReservationForm(self.data(guests_count=5))

        self.assertEqual(form.errors['tables'], ['Not enough capacity for all guests.'])

    def test_out_of_service_table_cannot_be_chosen(self):
        broken = Table.objects.create(number=2, capacity=4, location='garden', in_service=False)

        form = ReservationForm(self.data(tables=[broken.pk]))

        self.assertIn('tables', form.errors)

    def test_existing_booking_keeps_a_table_that_went_out_of_service(self):
        reservation = make_reservation(self.table, self.day, time(19, 0))
        Table.objects.filter(pk=self.table.pk).update(in_service=False)

        self.assertTrue(ReservationForm(self.data(), instance=reservation).is_valid())

    def test_overlapping_bookings_are_refused(self):
        make_reservation(self.table, self.day, time(19, 0))

        for start in ['17:01', '20:00', '20:59']:
            with self.subTest(start):
                form = ReservationForm(self.data(time=start))
                self.assertEqual(form.errors['tables'], ['One or more tables are already reserved.'])

    def test_back_to_back_bookings_are_allowed(self):
        make_reservation(self.table, self.day, time(19, 0))

        for start in ['17:00', '21:00']:
            with self.subTest(start):
                self.assertTrue(ReservationForm(self.data(time=start)).is_valid())

    def test_overlap_is_found_across_midnight(self):
        make_reservation(self.table, self.day, time(23, 0))
        next_day = (self.day + timedelta(days=1)).isoformat()

        form = ReservationForm(self.data(date=next_day, time='00:30'))

        self.assertEqual(form.errors['tables'], ['One or more tables are already reserved.'])

    def test_cancelled_booking_frees_the_table(self):
        make_reservation(self.table, self.day, time(19, 0), status='cancelled')

        self.assertTrue(ReservationForm(self.data()).is_valid())

    def test_editing_a_booking_does_not_clash_with_itself(self):
        reservation = make_reservation(self.table, self.day, time(19, 0))

        self.assertTrue(ReservationForm(self.data(time='19:30'), instance=reservation).is_valid())

    def test_staff_can_cancel_a_past_booking(self):
        reservation = make_reservation(self.table, timezone.localdate() - timedelta(days=1), time(19, 0))
        data = self.data(date=reservation.date.isoformat())

        cancelled = ReservationUpdateForm({**data, 'status': 'cancelled'}, instance=reservation)
        confirmed = ReservationUpdateForm({**data, 'status': 'confirmed'}, instance=reservation)

        self.assertTrue(cancelled.is_valid())
        self.assertEqual(confirmed.errors['date'], ['Reservation cannot be in the past.'])
