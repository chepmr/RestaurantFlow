from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from project_apps.accounts.testing import make_user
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


class ReviewViewTests(TestCase):
    def setUp(self):
        self.dish = Dish.objects.create(name='Tarator', category='starter', price=Decimal('3.80'))
        self.author = make_user('ivan')
        self.client.force_login(self.author)

    def test_anonymous_user_is_sent_to_login(self):
        self.client.logout()
        url = reverse('review_create', args=[self.dish.pk])

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_create_sets_author_and_dish(self):
        response = self.client.post(reverse('review_create', args=[self.dish.pk]), {'rating': 4, 'comment': 'Fresh.'})

        self.assertRedirects(response, reverse('dish_detail', args=[self.dish.pk]))
        review = Review.objects.get()
        self.assertEqual((review.author, review.dish, review.rating), (self.author, self.dish, 4))

    def test_rating_is_required(self):
        response = self.client.post(reverse('review_create', args=[self.dish.pk]), {'rating': '', 'comment': ''})

        self.assertFormError(response.context['form'], 'rating', 'Please choose a rating.')
        self.assertFalse(Review.objects.exists())

    def test_second_review_of_the_same_dish_opens_the_existing_one(self):
        review = Review.objects.create(author=self.author, dish=self.dish, rating=3)

        response = self.client.post(reverse('review_create', args=[self.dish.pk]), {'rating': 5})

        self.assertRedirects(response, reverse('review_update', args=[review.pk]))
        self.assertEqual(Review.objects.count(), 1)

    def test_author_can_edit_their_review(self):
        review = Review.objects.create(author=self.author, dish=self.dish, rating=3)

        self.client.post(reverse('review_update', args=[review.pk]), {'rating': 5, 'comment': 'Better now.'})

        review.refresh_from_db()
        self.assertEqual((review.rating, review.comment), (5, 'Better now.'))

    def test_other_users_cannot_edit_or_delete_a_review(self):
        review = Review.objects.create(author=make_user('maria'), dish=self.dish, rating=3)

        edit = self.client.post(reverse('review_update', args=[review.pk]), {'rating': 1})
        delete = self.client.post(reverse('review_delete', args=[review.pk]))

        self.assertEqual((edit.status_code, delete.status_code), (404, 404))
        review.refresh_from_db()
        self.assertEqual(review.rating, 3)

    def test_manager_can_delete_but_not_edit_another_users_review(self):
        review = Review.objects.create(author=self.author, dish=self.dish, rating=3)
        self.client.force_login(make_user('manager', 'Managers'))

        edit = self.client.get(reverse('review_update', args=[review.pk]))
        delete = self.client.post(reverse('review_delete', args=[review.pk]))

        self.assertEqual(edit.status_code, 404)
        self.assertRedirects(delete, reverse('dish_detail', args=[self.dish.pk]))
        self.assertFalse(Review.objects.exists())

    def test_dish_detail_shows_average_rating_and_reviews(self):
        Review.objects.create(author=self.author, dish=self.dish, rating=4, comment='Nice and cold.')
        Review.objects.create(author=make_user('maria'), dish=self.dish, rating=5)

        response = self.client.get(reverse('dish_detail', args=[self.dish.pk]))

        self.assertContains(response, '4.5 / 5')
        self.assertContains(response, 'from 2 reviews')
        self.assertContains(response, 'Nice and cold.')
        self.assertContains(response, 'Edit Your Review')
