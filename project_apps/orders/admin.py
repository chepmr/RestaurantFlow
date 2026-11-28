from django.contrib import admin

from project_apps.orders.forms import BaseOrderItemFormSet, OrderForm, OrderItemForm, OrderUpdateForm
from project_apps.orders.models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    form = OrderItemForm
    formset = BaseOrderItemFormSet
    extra = 1
    min_num = 1
    readonly_fields = ['unit_price']

    def get_formset(self, request, obj=None, **kwargs):
        # The admin does not enforce min_num unless validate_min is passed.
        kwargs['validate_min'] = True
        return super().get_formset(request, obj, **kwargs)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'table', 'customer', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['notes']
    list_select_related = ['table', 'customer']
    inlines = [OrderItemInline]

    def get_form(self, request, obj=None, **kwargs):
        # Same forms as the site: new orders start as Pending, and the table
        # of an existing order cannot be changed.
        kwargs['form'] = OrderUpdateForm if obj else OrderForm
        return super().get_form(request, obj, **kwargs)
