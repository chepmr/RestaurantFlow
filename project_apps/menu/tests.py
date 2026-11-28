from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from project_apps.menu.models import Allergen, Dish


class DishAllergenTests(TestCase):
    def setUp(self):
        self.gluten = Allergen.objects.create(name='Gluten')
        self.milk = Allergen.objects.create(name='Milk')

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

    def test_dish_detail_lists_only_its_allergens(self):
        dish = Dish.objects.create(name='Tarator', category='starter', price=Decimal('3.80'))
        dish.allergens.add(self.milk)

        response = self.client.get(reverse('dish_detail', args=[dish.pk]))

        self.assertContains(response, 'Milk')
        self.assertNotContains(response, 'Gluten')
