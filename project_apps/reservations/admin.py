from django.contrib import admin

from project_apps.reservations.forms import ReservationUpdateForm, TableForm
from project_apps.reservations.models import Reservation, Table


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    form = TableForm
    list_display = ['number', 'capacity', 'location', 'in_service']
    list_filter = ['location', 'in_service']
    ordering = ['number']


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    # The site's form keeps the capacity and overlapping-reservation checks.
    form = ReservationUpdateForm
    list_display = ['customer_name', 'phone_number', 'date', 'time', 'guests_count', 'status']
    list_filter = ['status', 'date']
    search_fields = ['customer_name', 'phone_number']
    date_hierarchy = 'date'
    ordering = ['date', 'time']
