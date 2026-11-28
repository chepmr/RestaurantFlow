from django.contrib import admin

from project_apps.orders.forms import OrderForm, OrderUpdateForm
from project_apps.orders.models import Order


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'table', 'customer', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['notes']
    list_select_related = ['table', 'customer']

    def get_form(self, request, obj=None, **kwargs):
        # Same forms as the site: new orders start as Pending, and the table
        # of an existing order cannot be changed.
        kwargs['form'] = OrderUpdateForm if obj else OrderForm
        return super().get_form(request, obj, **kwargs)
