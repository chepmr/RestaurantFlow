from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from project_apps.accounts.models import AppUser


@admin.register(AppUser)
class AppUserAdmin(UserAdmin):
    list_display = ['username', 'email', 'first_name', 'last_name', 'phone_number', 'is_staff']
    search_fields = ['username', 'email', 'first_name', 'last_name', 'phone_number']

    fieldsets = UserAdmin.fieldsets + (
        ('Contact', {'fields': ('phone_number', 'avatar')}),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Contact', {'fields': ('email', 'first_name', 'last_name', 'phone_number')}),
    )
