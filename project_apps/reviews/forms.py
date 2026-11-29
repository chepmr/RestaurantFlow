from django import forms

from project_apps.reviews.models import Review

# The model field has no choices, so the dropdown lives on the widget only;
# the field's 1-5 validators still check the submitted value.
RATING_CHOICES = [
    ('', 'Choose a rating'),
    (5, '5 - Excellent'),
    (4, '4 - Very good'),
    (3, '3 - Good'),
    (2, '2 - Fair'),
    (1, '1 - Poor'),
]


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['rating', 'comment']

        labels = {
            'rating': 'Rating',
            'comment': 'Comment',
        }

        widgets = {
            'rating': forms.Select(choices=RATING_CHOICES, attrs={'class': 'form-select'}),
            'comment': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'What did you like or dislike about this dish?',
                'rows': 4,
            }),
        }

        help_texts = {
            'comment': 'Optional.',
        }

        error_messages = {
            'rating': {
                'required': 'Please choose a rating.',
                'invalid': 'Please choose a rating from 1 to 5.',
                'min_value': 'Please choose a rating from 1 to 5.',
                'max_value': 'Please choose a rating from 1 to 5.',
            },
        }
