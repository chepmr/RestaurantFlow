from django.contrib import admin

from project_apps.reviews.models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['dish', 'author', 'rating', 'created_at']
    list_filter = ['rating', 'created_at']
    search_fields = ['dish__name', 'author__username', 'comment']
    list_select_related = ['dish', 'author']
