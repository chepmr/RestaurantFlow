from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from project_apps.accounts.testing import make_user
from project_apps.menu.forms import DishForm
from project_apps.menu.models import Allergen, Dish
from project_apps.orders.models import Order, OrderItem
from project_apps.reservations.models import Table


class DishAllergenTests(TestCase):
    def setUp(self):
        self.gluten = Allergen.objects.create(name='Gluten')
        self.milk = Allergen.objects.create(name='Milk')
        self.client.force_login(make_user('manager', 'Managers'))

    def test_create_dish_saves_selected_allergens(self):
        response = self.client.post(reverse('dish_create'), {
            'name': 'Banitsa',
            'category': 'starter',
            'description': '',
            'price': '4.50',
            'is_available': 'on',
            'allergens': [self.gluten.pk, self.milk.pk],
        })

        self.assertRedirects(response, reverse('dish_list'))
        dish = Dish.objects.get(name='Banitsa')
        self.assertQuerySetEqual(dish.allergens.all(), [self.gluten, self.milk])

    def test_allergen_checkboxes_are_grouped_under_a_legend(self):
        response = self.client.get(reverse('dish_create'))

        self.assertContains(response, '<legend class="form-label fw-semibold fs-6">')
        self.assertNotContains(response, 'for=""')

    def test_dish_detail_lists_only_its_allergens(self):
        dish = Dish.objects.create(name='Tarator', category='starter', price=Decimal('3.80'))
        dish.allergens.add(self.milk)

        response = self.client.get(reverse('dish_detail', args=[dish.pk]))

        self.assertContains(response, 'Milk')
        self.assertNotContains(response, 'Gluten')


class DishAccessTests(TestCase):
    def setUp(self):
        self.dish = Dish.objects.create(name='Tarator', category='starter', price=Decimal('3.80'))

    def test_anonymous_user_can_browse_the_menu_without_manage_links(self):
        response = self.client.get(reverse('dish_list'))

        self.assertContains(response, 'Tarator')
        self.assertNotContains(response, reverse('dish_create'))
        self.assertNotContains(response, reverse('dish_update', args=[self.dish.pk]))

    def test_anonymous_user_is_sent_to_login_to_add_a_dish(self):
        url = reverse('dish_create')

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_customer_cannot_add_or_delete_dishes(self):
        self.client.force_login(make_user('ivan'))

        create = self.client.get(reverse('dish_create'))
        delete = self.client.post(reverse('dish_delete', args=[self.dish.pk]))

        self.assertEqual(create.status_code, 403)
        self.assertEqual(delete.status_code, 403)
        self.assertTrue(Dish.objects.filter(pk=self.dish.pk).exists())


class DishListPaginationTests(TestCase):
    def test_page_links_keep_the_category_filter(self):
        names = ['Banitsa', 'Tarator', 'Shopska', 'Snezhanka', 'Lyutenitsa', 'Kyopolou',
                 'Sirene', 'Kashkaval', 'Lukanka', 'Pastarma', 'Sudzhuk']
        for name in names:
            Dish.objects.create(name=name, category='starter', price=Decimal('4.00'))
        Dish.objects.create(name='Kavarma', category='main_dish', price=Decimal('12.00'))

        response = self.client.get(reverse('dish_list'), {'category': 'starter'})

        self.assertContains(response, 'href="?category=starter&amp;page=2"')
        self.assertNotContains(response, 'Kavarma')


class DishFormTests(TestCase):
    def data(self, **fields):
        return {'name': 'Banitsa', 'category': 'starter', 'description': '', 'price': '4.50', **fields}

    def test_name_rules(self):
        cases = {
            'Banitsa!': 'Dish name can contain only letters, numbers, spaces and hyphens.',
            '7 - 11': 'Dish name can contain only letters, numbers, spaces and hyphens.',
            '123': 'Please enter a valid dish name.',
        }

        for name, message in cases.items():
            with self.subTest(name):
                self.assertEqual(DishForm(self.data(name=name)).errors['name'], [message])

    def test_names_with_digits_and_hyphens_are_allowed(self):
        self.assertTrue(DishForm(self.data(name='Kebapche-3 Pieces')).is_valid())

    def test_price_must_be_at_least_fifty_cents(self):
        self.assertIn('price', DishForm(self.data(price='0.49')).errors)
        self.assertTrue(DishForm(self.data(price='0.50')).is_valid())


class DishDeletePageTests(TestCase):
    def setUp(self):
        self.dish = Dish.objects.create(name='Tarator', category='starter', price=Decimal('3.80'))
        self.client.force_login(make_user('manager', 'Managers'))

    def test_dish_in_an_order_is_kept(self):
        order = Order.objects.create(table=Table.objects.create(number=1, capacity=2, location='indoor'))
        OrderItem.objects.create(order=order, dish=self.dish, quantity=1, unit_price=self.dish.price)

        page = self.client.get(reverse('dish_delete', args=[self.dish.pk]))
        response = self.client.post(reverse('dish_delete', args=[self.dish.pk]))

        self.assertTrue(page.context['has_orders'])
        self.assertRedirects(response, reverse('dish_detail', args=[self.dish.pk]))
        self.assertTrue(Dish.objects.filter(pk=self.dish.pk).exists())

    def test_dish_without_orders_is_deleted(self):
        response = self.client.post(reverse('dish_delete', args=[self.dish.pk]))

        self.assertRedirects(response, reverse('dish_list'))
        self.assertFalse(Dish.objects.filter(pk=self.dish.pk).exists())
