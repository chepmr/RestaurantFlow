from django.contrib import admin

from project_apps.menu.forms import DishForm
from project_apps.menu.models import Allergen, Dish


@admin.register(Allergen)
class AllergenAdmin(admin.ModelAdmin):
    list_display = ['name']
    search_fields = ['name']


@admin.register(Dish)
class DishAdmin(admin.ModelAdmin):
    form = DishForm
    list_display = ['name', 'category', 'price', 'is_available']
    list_filter = ['category', 'is_available', 'allergens']
    search_fields = ['name', 'description']
