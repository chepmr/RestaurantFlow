from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from project_apps.menu.models import Dish
from project_apps.reviews.models import Review

UserModel = get_user_model()


class ReviewModelTests(TestCase):
    def setUp(self):
        self.author = UserModel.objects.create_user('ivan', 'ivan@example.com', 'Tasty-Table-2026')
        self.dish = Dish.objects.create(name='Shopska Salad', category='starter', price=Decimal('7.50'))

    def test_second_review_of_same_dish_by_same_author_is_rejected(self):
        Review.objects.create(author=self.author, dish=self.dish, rating=4)
        duplicate = Review(author=self.author, dish=self.dish, rating=5)

        with self.assertRaisesMessage(ValidationError, 'You have already reviewed this dish.'):
            duplicate.full_clean()

    def test_rating_outside_one_to_five_is_rejected(self):
        for rating in (0, 6):
            with self.subTest(rating=rating):
                with self.assertRaises(ValidationError) as error:
                    Review(author=self.author, dish=self.dish, rating=rating).full_clean()

                self.assertIn('rating', error.exception.message_dict)

    def test_ratings_one_and_five_are_accepted(self):
        for rating in (1, 5):
            with self.subTest(rating=rating):
                Review(author=self.author, dish=self.dish, rating=rating).full_clean()
