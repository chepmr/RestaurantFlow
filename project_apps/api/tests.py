from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from project_apps.accounts.testing import PASSWORD, make_user
from project_apps.menu.models import Allergen, Dish
from project_apps.orders.models import Order, OrderItem
from project_apps.reservations.models import Table
from project_apps.reviews.models import Review


class DishApiTests(APITestCase):
    def setUp(self):
        self.gluten = Allergen.objects.create(name='Gluten')
        self.salad = Dish.objects.create(name='Shopska Salad', category='starter', price=Decimal('7.50'))
        self.cake = Dish.objects.create(name='Garash Cake', category='dessert', price=Decimal('6.00'))
        self.cake.allergens.add(self.gluten)

    def new_dish_data(self, **fields):
        return {'name': 'Banitsa', 'category': 'starter', 'price': '4.20', 'allergens': ['Gluten'], **fields}

    def test_anyone_can_read_the_menu_with_ratings(self):
        Review.objects.create(author=make_user('ana'), dish=self.cake, rating=5)
        Review.objects.create(author=make_user('ivo'), dish=self.cake, rating=4)

        response = self.client.get(reverse('api:dish-detail', args=[self.cake.pk]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['allergens'], ['Gluten'])
        self.assertEqual(response.data['price'], '6.00')
        self.assertEqual(response.data['average_rating'], 4.5)
        self.assertEqual(response.data['reviews_count'], 2)

    def test_list_filters_by_category(self):
        response = self.client.get(reverse('api:dish-list'), {'category': 'dessert'})

        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['name'], 'Garash Cake')

    def test_anonymous_user_cannot_create_a_dish(self):
        response = self.client.post(reverse('api:dish-list'), self.new_dish_data(), format='json')

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(Dish.objects.filter(name='Banitsa').exists())

    def test_waiter_cannot_create_a_dish(self):
        self.client.force_login(make_user('waiter', 'Waiters'))

        response = self.client.post(reverse('api:dish-list'), self.new_dish_data(), format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Dish.objects.filter(name='Banitsa').exists())

    def test_manager_creates_a_dish(self):
        self.client.force_login(make_user('manager', 'Managers'))

        response = self.client.post(reverse('api:dish-list'), self.new_dish_data(), format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        dish = Dish.objects.get(name='Banitsa')
        self.assertEqual(dish.price, Decimal('4.20'))
        self.assertEqual(list(dish.allergens.values_list('name', flat=True)), ['Gluten'])
        self.assertIsNone(response.data['average_rating'])
        self.assertEqual(response.data['reviews_count'], 0)

    def test_model_validators_apply(self):
        self.client.force_login(make_user('manager', 'Managers'))

        response = self.client.post(
            reverse('api:dish-list'),
            self.new_dish_data(name='Banitsa!', price='0.10', allergens=['Nuts']),
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data), {'name', 'price', 'allergens'})
        self.assertFalse(Dish.objects.filter(name__startswith='Banitsa').exists())

    def test_manager_updates_a_dish(self):
        self.client.force_login(make_user('manager', 'Managers'))

        response = self.client.patch(reverse('api:dish-detail', args=[self.salad.pk]), {'price': '8.00'}, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.salad.refresh_from_db()
        self.assertEqual(self.salad.price, Decimal('8.00'))
        self.assertEqual(response.data['reviews_count'], 0)

    def test_dish_in_an_order_cannot_be_deleted(self):
        order = Order.objects.create(table=Table.objects.create(number=1, capacity=2, location='indoor'))
        OrderItem.objects.create(order=order, dish=self.salad, quantity=1, unit_price=self.salad.price)
        self.client.force_login(make_user('manager', 'Managers'))

        response = self.client.delete(reverse('api:dish-detail', args=[self.salad.pk]))

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(Dish.objects.filter(pk=self.salad.pk).exists())

    def test_manager_deletes_a_dish_without_orders(self):
        self.client.force_login(make_user('manager', 'Managers'))

        response = self.client.delete(reverse('api:dish-detail', args=[self.cake.pk]))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Dish.objects.filter(pk=self.cake.pk).exists())


class OrderApiTests(APITestCase):
    def setUp(self):
        self.table = Table.objects.create(number=3, capacity=4, location='indoor')
        self.salad = Dish.objects.create(name='Shopska Salad', category='starter', price=Decimal('7.50'))
        self.customer = make_user('customer')
        self.other_customer = make_user('other')
        self.own_order = self.make_order(self.customer)
        self.other_order = self.make_order(self.other_customer)

    def make_order(self, customer):
        order = Order.objects.create(table=self.table, customer=customer)
        OrderItem.objects.create(order=order, dish=self.salad, quantity=2, unit_price=self.salad.price)

        return order

    def advance(self, order, shown_status):
        return self.client.post(reverse('api:order-advance', args=[order.pk]), {'status': shown_status}, format='json')

    def test_anonymous_user_gets_401(self):
        response = self.client.get(reverse('api:order-list'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_sees_only_own_orders(self):
        self.client.force_login(self.customer)

        response = self.client.get(reverse('api:order-list'))

        self.assertEqual([order['id'] for order in response.data['results']], [self.own_order.pk])
        order = response.data['results'][0]
        self.assertEqual(order['table'], 3)
        self.assertEqual(order['customer'], 'customer')
        self.assertEqual(order['total_price'], '15.00')
        self.assertEqual(order['items'][0]['dish_name'], 'Shopska Salad')
        self.assertEqual(order['items'][0]['line_total'], '15.00')

    def test_customer_gets_404_for_another_customers_order(self):
        self.client.force_login(self.customer)

        response = self.client.get(reverse('api:order-detail', args=[self.other_order.pk]))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_staff_see_all_orders(self):
        self.client.force_login(make_user('waiter', 'Waiters'))

        response = self.client.get(reverse('api:order-list'))

        self.assertEqual(response.data['count'], 2)

    def test_orders_cannot_be_changed_through_the_list_endpoints(self):
        self.client.force_login(make_user('manager', 'Managers'))

        response = self.client.delete(reverse('api:order-detail', args=[self.own_order.pk]))

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(Order.objects.filter(pk=self.own_order.pk).exists())

    def test_waiter_advances_an_order(self):
        self.client.force_login(make_user('waiter', 'Waiters'))

        response = self.advance(self.own_order, 'pending')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'preparing')
        self.own_order.refresh_from_db()
        self.assertEqual(self.own_order.status, Order.Status.PREPARING)

    def test_stale_advance_is_rejected_and_changes_nothing(self):
        self.client.force_login(make_user('waiter', 'Waiters'))
        self.advance(self.own_order, 'pending')

        response = self.advance(self.own_order, 'pending')

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.own_order.refresh_from_db()
        self.assertEqual(self.own_order.status, Order.Status.PREPARING)

    def test_served_order_cannot_advance(self):
        Order.objects.filter(pk=self.own_order.pk).update(status=Order.Status.SERVED)
        self.client.force_login(make_user('waiter', 'Waiters'))

        response = self.advance(self.own_order, 'served')

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_advance_needs_a_valid_status(self):
        self.client.force_login(make_user('waiter', 'Waiters'))

        response = self.advance(self.own_order, 'cooking')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.own_order.refresh_from_db()
        self.assertEqual(self.own_order.status, Order.Status.PENDING)

    def test_customer_cannot_advance_own_order(self):
        self.client.force_login(self.customer)

        response = self.advance(self.own_order, 'pending')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.own_order.refresh_from_db()
        self.assertEqual(self.own_order.status, Order.Status.PENDING)


class TokenApiTests(APITestCase):
    def test_token_login_gives_access_to_own_orders(self):
        user = make_user('customer')

        response = self.client.post(reverse('api:token'), {'username': 'customer', 'password': PASSWORD})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['token'], Token.objects.get(user=user).key)

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {response.data["token"]}')
        self.assertEqual(self.client.get(reverse('api:order-list')).status_code, status.HTTP_200_OK)

    def test_wrong_password_gets_no_token(self):
        make_user('customer')

        response = self.client.post(reverse('api:token'), {'username': 'customer', 'password': 'wrong'})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Token.objects.exists())
