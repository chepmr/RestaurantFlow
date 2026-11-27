from django.contrib import admin

from project_apps.menu.forms import DishForm
from project_apps.menu.models import Dish


@admin.register(Dish)
class DishAdmin(admin.ModelAdmin):
    form = DishForm
    list_display = ['name', 'category', 'price', 'is_available']
    list_filter = ['category', 'is_available']
    search_fields = ['name', 'description']
