from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from project_apps.accounts.testing import make_user
from project_apps.menu.models import Dish
from project_apps.orders.models import Order, OrderItem
from project_apps.orders.tasks import notify_order_ready
from project_apps.reservations.models import Table

UserModel = get_user_model()


def order_data(table, rows, prefix='items', initial_forms=0, **fields):
    data = {
        'table': table.pk,
        'notes': '',
        f'{prefix}-TOTAL_FORMS': len(rows),
        f'{prefix}-INITIAL_FORMS': initial_forms,
        f'{prefix}-MIN_NUM_FORMS': 1,
        f'{prefix}-MAX_NUM_FORMS': 1000,
        **fields,
    }

    for index, row in enumerate(rows):
        for name, value in row.items():
            data[f'{prefix}-{index}-{name}'] = value

    return data


class OrderTestCase(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=1, capacity=4, location='indoor')
        self.salad = Dish.objects.create(name='Shopska Salad', category='starter', price=Decimal('7.50'))
        self.soup = Dish.objects.create(name='Tarator', category='starter', price=Decimal('3.80'))
        self.manager = make_user('manager', 'Managers')
        self.client.force_login(self.manager)

    def make_order(self, *items, **fields):
        order = Order.objects.create(table=self.table, **fields)

        for dish, quantity in items:
            OrderItem.objects.create(order=order, dish=dish, quantity=quantity, unit_price=dish.price)

        return order


class OrderCreateViewTests(OrderTestCase):
    def test_create_saves_items_with_current_prices(self):
        response = self.client.post(reverse('order_create'), order_data(self.table, [
            {'dish': self.salad.pk, 'quantity': 2},
            {'dish': self.soup.pk, 'quantity': 1},
            {'dish': '', 'quantity': 1},
        ]))

        self.assertRedirects(response, reverse('orders_list'))
        order = Order.objects.get()
        self.assertEqual(
            sorted(order.items.values_list('dish__name', 'quantity', 'unit_price')),
            [('Shopska Salad', 2, Decimal('7.50')), ('Tarator', 1, Decimal('3.80'))],
        )
        self.assertEqual(order.total_price, Decimal('18.80'))

    def test_create_without_dishes_is_rejected(self):
        response = self.client.post(reverse('order_create'), order_data(self.table, [
            {'dish': '', 'quantity': 1},
        ]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['item_formset'].non_form_errors(), ['Please add at least one dish.'])
        self.assertFalse(Order.objects.exists())

    def test_same_dish_twice_is_rejected(self):
        response = self.client.post(reverse('order_create'), order_data(self.table, [
            {'dish': self.salad.pk, 'quantity': 1},
            {'dish': self.salad.pk, 'quantity': 2},
        ]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['item_formset'].non_form_errors(),
            ['Each dish can be added only once. Change its quantity instead.'],
        )
        self.assertFalse(Order.objects.exists())

    def test_zero_quantity_is_rejected(self):
        response = self.client.post(reverse('order_create'), order_data(self.table, [
            {'dish': self.salad.pk, 'quantity': 0},
        ]))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_unavailable_dish_cannot_be_added(self):
        self.salad.is_available = False
        self.salad.save()

        response = self.client.post(reverse('order_create'), order_data(self.table, [
            {'dish': self.salad.pk, 'quantity': 1},
        ]))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_create_page_offers_empty_dish_rows(self):
        response = self.client.get(reverse('order_create'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['item_formset'].prefix, 'items')
        # min_num=1 plus extra=2.
        self.assertEqual(len(response.context['item_formset'].forms), 3)

    def test_missing_table_shows_the_dish_row_errors_too(self):
        data = order_data(self.table, [{'dish': self.salad.pk, 'quantity': 0}])
        data['table'] = ''

        response = self.client.post(reverse('order_create'), data)

        self.assertEqual(response.status_code, 200)
        self.assertIn('table', response.context['form'].errors)
        self.assertIn('quantity', response.context['item_formset'].forms[0].errors)
        self.assertFalse(Order.objects.exists())


class OrderUpdateViewTests(OrderTestCase):
    def update_data(self, order, rows):
        return order_data(self.table, rows, initial_forms=order.items.count(), status=order.status)

    def test_menu_price_change_does_not_alter_existing_order(self):
        order = self.make_order((self.salad, 2))

        self.salad.price = Decimal('9.00')
        self.salad.save()

        self.assertEqual(order.total_price, Decimal('15.00'))

    def test_changing_quantity_keeps_the_original_price(self):
        order = self.make_order((self.salad, 1))
        item = order.items.get()
        self.salad.price = Decimal('9.00')
        self.salad.save()

        response = self.client.post(reverse('order_update', args=[order.pk]), self.update_data(order, [
            {'id': item.pk, 'dish': self.salad.pk, 'quantity': 3},
        ]))

        self.assertRedirects(response, reverse('orders_list'))
        item.refresh_from_db()
        self.assertEqual((item.quantity, item.unit_price), (3, Decimal('7.50')))

    def test_changing_the_dish_takes_its_current_price(self):
        order = self.make_order((self.salad, 1))
        item = order.items.get()

        self.client.post(reverse('order_update', args=[order.pk]), self.update_data(order, [
            {'id': item.pk, 'dish': self.soup.pk, 'quantity': 1},
        ]))

        item.refresh_from_db()
        self.assertEqual((item.dish, item.unit_price), (self.soup, Decimal('3.80')))

    def test_unavailable_dish_already_in_order_can_stay(self):
        order = self.make_order((self.salad, 1))
        item = order.items.get()
        self.salad.is_available = False
        self.salad.save()

        response = self.client.post(reverse('order_update', args=[order.pk]), self.update_data(order, [
            {'id': item.pk, 'dish': self.salad.pk, 'quantity': 2},
        ]))

        self.assertRedirects(response, reverse('orders_list'))
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)

    def test_removing_a_row_deletes_the_item(self):
        order = self.make_order((self.salad, 1), (self.soup, 1))
        salad_item, soup_item = order.items.order_by('dish__name')

        self.client.post(reverse('order_update', args=[order.pk]), self.update_data(order, [
            {'id': salad_item.pk, 'dish': self.salad.pk, 'quantity': 1},
            {'id': soup_item.pk, 'dish': self.soup.pk, 'quantity': 1, 'DELETE': 'on'},
        ]))

        self.assertQuerySetEqual(order.items.all(), [salad_item])

    def test_removing_every_row_is_rejected(self):
        order = self.make_order((self.salad, 1))
        item = order.items.get()

        response = self.client.post(reverse('order_update', args=[order.pk]), self.update_data(order, [
            {'id': item.pk, 'dish': self.salad.pk, 'quantity': 1, 'DELETE': 'on'},
        ]))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(OrderItem.objects.filter(pk=item.pk).exists())

    @patch('project_apps.orders.tasks.notify_order_ready')
    def test_marking_a_customer_order_ready_queues_an_email(self, task):
        order = self.make_order((self.salad, 1), status=Order.Status.PREPARING, customer=make_user('ivan'))
        data = self.update_data(order, [{'id': order.items.get().pk, 'dish': self.salad.pk, 'quantity': 1}])
        data['status'] = Order.Status.READY

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse('order_update', args=[order.pk]), data)

        self.assertRedirects(response, reverse('orders_list'))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.READY)
        task.delay.assert_called_once_with(order.pk)

    @patch('project_apps.orders.tasks.notify_order_ready')
    def test_editing_a_ready_order_does_not_queue_another_email(self, task):
        order = self.make_order((self.salad, 1), status=Order.Status.READY, customer=make_user('ivan'))
        data = self.update_data(order, [{'id': order.items.get().pk, 'dish': self.salad.pk, 'quantity': 2}])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse('order_update', args=[order.pk]), data)

        self.assertRedirects(response, reverse('orders_list'))
        self.assertEqual(order.items.get().quantity, 2)
        task.delay.assert_not_called()


class OrderPagesTests(OrderTestCase):
    def test_detail_and_list_show_line_totals_and_order_total(self):
        order = self.make_order((self.salad, 2), (self.soup, 1))

        detail = self.client.get(reverse('order_detail', args=[order.pk]))
        orders_list = self.client.get(reverse('orders_list'))

        self.assertContains(detail, '15.00 €')
        self.assertContains(detail, '18.80 €')
        self.assertContains(orders_list, '18.80 €')


class OrderAccessTests(OrderTestCase):
    def setUp(self):
        super().setUp()
        self.customer = make_user('ivan')
        self.client.force_login(self.customer)

    def test_anonymous_user_is_sent_to_login(self):
        self.client.logout()
        url = reverse('order_create')

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_customer_order_is_linked_to_them(self):
        self.client.post(reverse('order_create'), order_data(self.table, [
            {'dish': self.salad.pk, 'quantity': 1},
        ]))

        self.assertEqual(Order.objects.get().customer, self.customer)

    def test_staff_order_for_a_guest_has_no_customer(self):
        self.client.force_login(self.manager)

        self.client.post(reverse('order_create'), order_data(self.table, [
            {'dish': self.salad.pk, 'quantity': 1},
        ]))

        self.assertIsNone(Order.objects.get().customer)

    def test_customer_sees_only_their_own_orders(self):
        own_order = self.make_order((self.salad, 1), customer=self.customer)
        self.make_order((self.soup, 1))

        response = self.client.get(reverse('orders_list'))

        self.assertQuerySetEqual(response.context['orders'], [own_order])

    def test_order_of_another_customer_is_not_found(self):
        other_order = self.make_order((self.salad, 1), customer=make_user('maria'))

        response = self.client.get(reverse('order_detail', args=[other_order.pk]))

        self.assertEqual(response.status_code, 404)

    def test_customer_cannot_edit_their_order(self):
        own_order = self.make_order((self.salad, 1), customer=self.customer)

        response = self.client.get(reverse('order_update', args=[own_order.pk]))

        self.assertEqual(response.status_code, 403)

    def test_customer_can_cancel_pending_order(self):
        own_order = self.make_order((self.salad, 1), customer=self.customer)

        response = self.client.post(reverse('order_delete', args=[own_order.pk]))

        self.assertRedirects(response, reverse('orders_list'))
        self.assertFalse(Order.objects.filter(pk=own_order.pk).exists())

    def test_customer_cannot_cancel_order_the_kitchen_started(self):
        own_order = self.make_order((self.salad, 1), customer=self.customer, status=Order.Status.PREPARING)

        page = self.client.get(reverse('order_delete', args=[own_order.pk]))
        response = self.client.post(reverse('order_delete', args=[own_order.pk]))

        self.assertFalse(page.context['can_delete'])
        self.assertRedirects(response, reverse('order_detail', args=[own_order.pk]))
        self.assertTrue(Order.objects.filter(pk=own_order.pk).exists())

    def test_waiter_can_change_status_but_cannot_delete(self):
        self.client.force_login(make_user('waiter', 'Waiters'))
        order = self.make_order((self.salad, 1))
        item = order.items.get()

        update = self.client.post(reverse('order_update', args=[order.pk]), order_data(self.table, [
            {'id': item.pk, 'dish': self.salad.pk, 'quantity': 1},
        ], initial_forms=1, status=Order.Status.PREPARING))
        delete = self.client.post(reverse('order_delete', args=[order.pk]))

        self.assertRedirects(update, reverse('orders_list'))
        self.assertEqual(delete.status_code, 404)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PREPARING)


class DishProtectionTests(OrderTestCase):
    def test_dish_in_an_order_cannot_be_deleted(self):
        self.make_order((self.salad, 1))

        with self.assertRaises(ProtectedError):
            self.salad.delete()

        self.assertTrue(Dish.objects.filter(pk=self.salad.pk).exists())


class OrderAdminTests(OrderTestCase):
    def test_admin_rejects_order_without_dishes(self):
        admin = UserModel.objects.create_superuser('boss', 'boss@example.com', 'Tasty-Table-2026')
        self.client.force_login(admin)

        response = self.client.post(reverse('admin:orders_order_add'), order_data(self.table, []))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_admin_saves_items_with_current_prices(self):
        admin = UserModel.objects.create_superuser('boss', 'boss@example.com', 'Tasty-Table-2026')
        self.client.force_login(admin)

        response = self.client.post(reverse('admin:orders_order_add'), order_data(self.table, [
            {'dish': self.salad.pk, 'quantity': 2},
        ]))

        self.assertRedirects(response, reverse('admin:orders_order_changelist'))
        self.assertEqual(Order.objects.get().total_price, Decimal('15.00'))

    @patch('project_apps.orders.tasks.notify_order_ready')
    def test_admin_marking_a_customer_order_ready_queues_an_email(self, task):
        admin = UserModel.objects.create_superuser('boss', 'boss@example.com', 'Tasty-Table-2026')
        self.client.force_login(admin)
        order = self.make_order((self.salad, 1), status=Order.Status.PREPARING, customer=make_user('ivan'))
        item = order.items.get()
        data = order_data(self.table, [
            {'id': item.pk, 'order': order.pk, 'dish': self.salad.pk, 'quantity': 1},
        ], initial_forms=1, status=Order.Status.READY)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse('admin:orders_order_change', args=[order.pk]), data)

        self.assertRedirects(response, reverse('admin:orders_order_changelist'))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.READY)
        task.delay.assert_called_once_with(order.pk)


class KitchenBoardTests(OrderTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(make_user('waiter', 'Waiters'))

    def advance(self, order, shown_status):
        return self.client.post(reverse('order_advance', args=[order.pk]), {'status': shown_status})

    def test_next_status_follows_the_kitchen_flow(self):
        order = Order(status=Order.Status.PENDING)
        flow = []

        while order.status:
            flow.append(order.status)
            order.status = order.next_status

        self.assertEqual(flow, ['pending', 'preparing', 'ready', 'served'])

    def test_board_shows_unfinished_orders_only(self):
        pending = self.make_order((self.salad, 1))
        ready = self.make_order((self.soup, 1), status=Order.Status.READY)
        served = self.make_order((self.salad, 2), status=Order.Status.SERVED)

        response = self.client.get(reverse('kitchen_board'))

        columns = {status.value: orders for status, orders in response.context['columns']}
        self.assertEqual(columns, {'pending': [pending], 'preparing': [], 'ready': [ready]})
        self.assertNotContains(response, f'Order #{served.pk}')

    def test_customer_cannot_open_the_board(self):
        self.client.force_login(make_user('ivan'))

        response = self.client.get(reverse('kitchen_board'))

        self.assertEqual(response.status_code, 403)

    def test_advance_moves_order_to_the_next_status(self):
        order = self.make_order((self.salad, 1))

        response = self.advance(order, 'pending')

        self.assertRedirects(response, reverse('kitchen_board'))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PREPARING)

    def test_second_click_from_a_stale_board_does_not_skip_a_status(self):
        order = self.make_order((self.salad, 1))

        self.advance(order, 'pending')
        self.advance(order, 'pending')

        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PREPARING)

    def test_served_order_cannot_advance(self):
        order = self.make_order((self.salad, 1), status=Order.Status.SERVED)

        self.advance(order, 'served')

        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SERVED)

    @patch('project_apps.orders.tasks.notify_order_ready')
    def test_customer_order_moving_to_ready_queues_an_email(self, task):
        order = self.make_order((self.salad, 1), status=Order.Status.PREPARING, customer=make_user('ivan'))

        with self.captureOnCommitCallbacks(execute=True):
            self.advance(order, 'preparing')

        task.delay.assert_called_once_with(order.pk)

    @patch('project_apps.orders.tasks.notify_order_ready')
    def test_other_steps_and_guest_orders_queue_no_email(self, task):
        customer_order = self.make_order((self.salad, 1), customer=make_user('ivan'))
        guest_order = self.make_order((self.soup, 1), status=Order.Status.PREPARING)

        with self.captureOnCommitCallbacks(execute=True):
            self.advance(customer_order, 'pending')
            self.advance(guest_order, 'preparing')

        guest_order.refresh_from_db()
        self.assertEqual(guest_order.status, Order.Status.READY)
        task.delay.assert_not_called()

    def test_advance_accepts_only_post(self):
        order = self.make_order((self.salad, 1))

        response = self.client.get(reverse('order_advance', args=[order.pk]))

        self.assertEqual(response.status_code, 405)


class OrderReadyEmailTests(OrderTestCase):
    def test_customer_is_told_the_order_is_ready(self):
        order = self.make_order((self.salad, 1), status=Order.Status.READY, customer=make_user('ivan', first_name='Ivan'))

        notify_order_ready(order.pk)

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['ivan@example.com'])
        self.assertEqual(email.subject, f'Your order #{order.pk} is ready')
        self.assertIn('Hello Ivan', email.body)
        self.assertIn('Table 1', email.body)

    def test_no_email_once_the_order_has_been_served(self):
        order = self.make_order((self.salad, 1), status=Order.Status.SERVED, customer=make_user('ivan'))

        notify_order_ready(order.pk)

        self.assertEqual(mail.outbox, [])
