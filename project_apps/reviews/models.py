from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    dish = models.ForeignKey('menu.Dish', on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['author', 'dish'],
                name='unique_review_per_author_and_dish',
                violation_error_message='You have already reviewed this dish.',
            ),
        ]

    def __str__(self):
        return f'{self.dish} - {self.rating}/5 by {self.author}'
