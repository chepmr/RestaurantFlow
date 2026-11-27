from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from project_apps.accounts.models import AppUser


class RegisterForm(UserCreationForm):
    error_messages = {
        **UserCreationForm.error_messages,
        'password_mismatch': 'The passwords do not match. Please enter the same password twice.',
    }

    class Meta(UserCreationForm.Meta):
        model = AppUser
        fields = ['username', 'email', 'first_name', 'last_name']

        labels = {
            'username': 'Username',
            'email': 'Email',
            'first_name': 'First Name',
            'last_name': 'Last Name',
        }

        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Choose a username'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'name@example.com'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your first name'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your last name'}),
        }

        help_texts = {
            'username': 'Up to 150 characters. Letters, digits and @/./+/-/_ only.',
            'email': 'Each email address can be used for only one account.',
        }

        error_messages = {
            'username': {
                'required': 'Please choose a username.',
                'unique': 'This username is already taken.',
            },
            'email': {
                'required': 'Email is required.',
                'invalid': 'Enter a valid email address.',
            },
            'first_name': {
                'required': 'Please enter your first name.',
            },
            'last_name': {
                'required': 'Please enter your last name.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Names are optional on the model (staff accounts created in the
        # admin may not have them) but required when customers register.
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True

        self.fields['password1'].label = 'Password'
        self.fields['password1'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Create a password'})
        self.fields['password2'].label = 'Confirm Password'
        self.fields['password2'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Repeat the password'})


class LoginForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'Incorrect username or password. Both fields are case-sensitive.',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['username'].label = 'Username'
        self.fields['username'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Enter your username'})
        self.fields['password'].label = 'Password'
        self.fields['password'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Enter your password'})


class ProfileEditForm(forms.ModelForm):
    class Meta:
        model = AppUser
        fields = ['username', 'email', 'first_name', 'last_name', 'phone_number', 'avatar']

        labels = {
            'username': 'Username',
            'email': 'Email',
            'first_name': 'First Name',
            'last_name': 'Last Name',
            'phone_number': 'Phone Number',
            'avatar': 'Profile Picture',
        }

        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your first name'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your last name'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+359888123456'}),
            'avatar': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/jpeg,image/png,image/webp'}),
        }

        help_texts = {
            'username': 'The username cannot be changed.',
            'email': 'The email address cannot be changed.',
            'phone_number': 'Optional. 8-15 digits, may start with +.',
            'avatar': 'Optional. JPG, PNG or WEBP, smaller than 2 MB.',
        }

        error_messages = {
            'first_name': {
                'required': 'Please enter your first name.',
            },
            'last_name': {
                'required': 'Please enter your last name.',
            },
            'avatar': {
                'invalid_image': 'Upload a valid image file.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Disabled fields ignore submitted values, so a tampered POST cannot
        # change the username or email.
        self.fields['username'].disabled = True
        self.fields['email'].disabled = True
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True
