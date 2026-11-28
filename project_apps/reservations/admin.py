from django.contrib import admin

from project_apps.reservations.forms import ReservationUpdateForm, TableForm
from project_apps.reservations.models import Reservation, Table


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    form = TableForm
    list_display = ['number', 'capacity', 'location', 'in_service']
    list_filter = ['location', 'in_service']
    ordering = ['number']

    def has_delete_permission(self, request, obj=None):
        # Same rule as TableDeleteView. Orders already block deletion through PROTECT.
        if obj is not None and obj.reservations.active().exists():
            return False

        return super().has_delete_permission(request, obj)


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    # The site's form keeps the capacity and overlapping-reservation checks.
    form = ReservationUpdateForm
    list_display = ['customer_name', 'customer', 'phone_number', 'date', 'time', 'guests_count', 'status']
    list_select_related = ['customer']
    list_filter = ['status', 'date']
    search_fields = ['customer_name', 'phone_number']
    date_hierarchy = 'date'
    ordering = ['date', 'time']
