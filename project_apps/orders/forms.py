from django import forms

from project_apps.orders.models import Order, OrderItem
from project_apps.menu.models import Dish
from project_apps.reservations.models import Table
from django.db.models import Q


class OrderForm(forms.ModelForm):

    class Meta:
        model = Order
        fields = ['table', 'notes']

        labels = {
            'table': 'Table',
            'notes': 'Additional Notes',
        }

        widgets = {
            'table': forms.Select(attrs={
                'class': 'form-select',
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Any instructions for your order.?',
                'rows': 3,
            }),
        }

        help_texts = {
            'table': 'Select the table for your order.',
            'notes': 'Optional instructions for your order.',
        }

        error_messages = {
            'table': {
                'required': 'Please select a table.',
                'invalid_choice': 'Please select a valid table.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['table'].queryset = Table.objects.filter(in_service=True ).order_by('number')


class OrderUpdateForm(OrderForm):
    class Meta(OrderForm.Meta):
        fields = ['table', 'status', 'notes']

        labels = {
            **OrderForm.Meta.labels,
            'status': 'Order Status',
        }

        widgets = {
            **OrderForm.Meta.widgets,
            'status': forms.Select(attrs={
                'class': 'form-select',
            }),
        }

        help_texts = {
            **OrderForm.Meta.help_texts,
            'status': 'Select the current status of the order.',
        }

        error_messages = {
            **OrderForm.Meta.error_messages,
            'status': {
                'invalid_choice': 'Please select a valid order status.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            self.fields['table'].queryset = Table.objects.filter(pk=self.instance.table_id)

        self.fields['table'].disabled = True

    def save(self, commit=True):
        order = super().save(commit)

        # Used by the edit page and the admin; the kitchen board queues it in Order.advance().
        if 'status' in self.changed_data:
            order.queue_ready_email()

        return order


class DishSelect(forms.Select):
    # Each option carries the dish price for the live total in the order form.
    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)

        if value:
            option['attrs']['data-price'] = value.instance.price

        return option


class OrderItemForm(forms.ModelForm):
    class Meta:
        model = OrderItem
        fields = ['dish', 'quantity']

        labels = {
            'dish': 'Dish',
            'quantity': 'Quantity',
        }

        widgets = {
            'dish': DishSelect(attrs={
                'class': 'form-select',
            }),
            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
            }),
        }

        error_messages = {
            'dish': {
                'required': 'Please select a dish.',
                'invalid_choice': 'Please select a valid dish.',
            },
            'quantity': {
                'required': 'Please enter a quantity.',
                'invalid': 'Enter a valid quantity.',
                'min_value': 'Quantity must be at least 1.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        available = Q(is_available=True)

        if self.instance.pk:
            available |= Q(pk=self.instance.dish_id)

        self.fields['dish'].queryset = Dish.objects.filter(available).order_by('category', 'name')
        self.fields['dish'].label_from_instance = lambda dish: f'{dish.name} - {dish.price:.2f} €'
        # Set here because the form field overwrites a widget min with its own minimum of 0.
        self.fields['quantity'].widget.attrs['min'] = 1

    def save(self, commit=True):
        item = super().save(commit=False)

        if 'dish' in self.changed_data:
            item.unit_price = item.dish.price

        if commit:
            item.save()

        return item


class BaseOrderItemFormSet(forms.BaseInlineFormSet):
    default_error_messages = {
        'too_few_forms': 'Please add at least one dish.',
    }

    def get_unique_error_message(self, unique_check):
        return 'Each dish can be added only once. Change its quantity instead.'


OrderItemFormSet = forms.inlineformset_factory(
    Order,
    OrderItem,
    form=OrderItemForm,
    formset=BaseOrderItemFormSet,
    extra=2,
    min_num=1,
    validate_min=True,
    can_delete=True,
)
