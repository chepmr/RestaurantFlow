import os
import shutil
import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from project_apps.accounts.groups import GROUP_PERMISSIONS

UserModel = get_user_model()
PASSWORD = 'Tasty-Table-2026'


def make_image_file(name='avatar.png', size=(20, 20), noise=False):
    # Random pixels do not compress, which makes it easy to exceed the size limit.
    if noise:
        image = Image.frombytes('RGB', size, os.urandom(size[0] * size[1] * 3))
    else:
        image = Image.new('RGB', size, 'green')

    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


class RegisterViewTests(TestCase):
    def registration_data(self, **overrides):
        data = {
            'username': 'ivan',
            'email': 'ivan@example.com',
            'first_name': 'Ivan',
            'last_name': 'Petrov',
            'password1': PASSWORD,
            'password2': PASSWORD,
        }
        data.update(overrides)
        return data

    def test_register_creates_user_and_logs_them_in(self):
        response = self.client.post(reverse('register'), self.registration_data())

        self.assertRedirects(response, reverse('profile_detail'))
        user = UserModel.objects.get(username='ivan')
        self.assertEqual(user.email, 'ivan@example.com')
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_register_rejects_duplicate_email(self):
        UserModel.objects.create_user('maria', 'ivan@example.com', PASSWORD)

        response = self.client.post(reverse('register'), self.registration_data())

        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'email', 'An account with this email already exists.')
        self.assertFalse(UserModel.objects.filter(username='ivan').exists())

    def test_register_rejects_mismatched_passwords(self):
        response = self.client.post(reverse('register'), self.registration_data(password2='Other-Table-2026'))

        self.assertFormError(
            response.context['form'], 'password2', 'The passwords do not match. Please enter the same password twice.',
        )
        self.assertFalse(UserModel.objects.filter(username='ivan').exists())

    def test_register_requires_first_and_last_name(self):
        response = self.client.post(reverse('register'), self.registration_data(first_name='', last_name=''))

        self.assertFormError(response.context['form'], 'first_name', 'Please enter your first name.')
        self.assertFormError(response.context['form'], 'last_name', 'Please enter your last name.')
        self.assertFalse(UserModel.objects.filter(username='ivan').exists())


class AuthenticationTests(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user('ivan', 'ivan@example.com', PASSWORD)

    def test_profile_pages_redirect_anonymous_users_to_login(self):
        for name in ['profile_detail', 'profile_edit', 'profile_delete']:
            with self.subTest(page=name):
                url = reverse(name)
                response = self.client.get(url)
                self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_login_with_wrong_password_shows_custom_error(self):
        response = self.client.post(reverse('login'), {'username': 'ivan', 'password': 'wrong-password'})

        self.assertContains(response, 'Incorrect username or password.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_accepts_only_post(self):
        self.client.force_login(self.user)

        get_response = self.client.get(reverse('logout'))
        self.assertEqual(get_response.status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)

        self.client.post(reverse('logout'))
        self.assertNotIn('_auth_user_id', self.client.session)


class ProfileViewTests(TestCase):
    def setUp(self):
        self.user = UserModel.objects.create_user(
            'ivan', 'ivan@example.com', PASSWORD, first_name='Ivan', last_name='Petrov',
        )
        self.client.force_login(self.user)

    def test_profile_edit_ignores_submitted_username_and_email(self):
        response = self.client.post(reverse('profile_edit'), {
            'username': 'hacker',
            'email': 'hacker@example.com',
            'first_name': 'Ivan',
            'last_name': 'Georgiev',
            'phone_number': '+359888123456',
        })

        self.assertRedirects(response, reverse('profile_detail'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'ivan')
        self.assertEqual(self.user.email, 'ivan@example.com')
        self.assertEqual(self.user.last_name, 'Georgiev')
        self.assertEqual(self.user.phone_number, '+359888123456')

    def test_profile_edit_rejects_invalid_phone_number(self):
        response = self.client.post(reverse('profile_edit'), {
            'first_name': 'Ivan',
            'last_name': 'Petrov',
            'phone_number': '12-34',
        })

        self.assertFormError(response.context['form'], 'phone_number', 'Enter a valid phone number (8-15 digits).')
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, '')

    def test_profile_delete_removes_user_and_logs_out(self):
        response = self.client.post(reverse('profile_delete'))

        self.assertRedirects(response, reverse('home'))
        self.assertFalse(UserModel.objects.filter(pk=self.user.pk).exists())
        self.assertNotIn('_auth_user_id', self.client.session)


class AvatarUploadTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.user = UserModel.objects.create_user(
            'ivan', 'ivan@example.com', PASSWORD, first_name='Ivan', last_name='Petrov',
        )
        self.client.force_login(self.user)

    def post_avatar(self, avatar):
        with override_settings(MEDIA_ROOT=self.media_root):
            return self.client.post(reverse('profile_edit'), {
                'first_name': 'Ivan',
                'last_name': 'Petrov',
                'avatar': avatar,
            })

    def test_valid_avatar_is_saved(self):
        response = self.post_avatar(make_image_file())

        self.assertRedirects(response, reverse('profile_detail'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar.name.startswith('avatars/'))
        self.assertTrue(os.path.exists(os.path.join(self.media_root, self.user.avatar.name)))

    def test_avatar_larger_than_limit_is_rejected(self):
        response = self.post_avatar(make_image_file(size=(1000, 1000), noise=True))

        self.assertFormError(response.context['form'], 'avatar', 'The avatar must be smaller than 2 MB.')
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_avatar_with_disallowed_extension_is_rejected(self):
        response = self.post_avatar(make_image_file(name='avatar.gif'))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].has_error('avatar', code='invalid_extension'))
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)


class GroupSetupTests(TestCase):
    def test_groups_are_created_with_expected_permissions(self):
        for group_name, app_permissions in GROUP_PERMISSIONS.items():
            with self.subTest(group=group_name):
                group = Group.objects.get(name=group_name)
                expected = {
                    (app_label, codename)
                    for app_label, codenames in app_permissions.items()
                    for codename in codenames
                }
                actual = set(group.permissions.values_list('content_type__app_label', 'codename'))
                self.assertEqual(actual, expected)
