from django.db import transaction
from django.http import HttpResponseRedirect
from django.urls import reverse_lazy
from project_apps.orders.forms import OrderItemFormSet, OrderUpdateForm, OrderForm
from project_apps.orders.models import Order
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView


class OrderListView(ListView):
    queryset = Order.objects.select_related('table').prefetch_related('items')
    template_name = 'orders/orders_list.html'
    context_object_name = 'orders'
    paginate_by = 10
    ordering = ['-created_at']


class OrderDetailView(DetailView):
    queryset = Order.objects.select_related('table').prefetch_related('items__dish')
    template_name = 'orders/orders_detail.html'
    context_object_name = 'order'


class OrderItemsMixin:
    """Saves the order together with its dish rows."""

    def get_item_formset(self, order):
        data = self.request.POST if self.request.method == 'POST' else None
        return OrderItemFormSet(data, instance=order, prefix='items')

    def get_context_data(self, **kwargs):
        if 'item_formset' not in kwargs:
            kwargs['item_formset'] = self.get_item_formset(self.object)

        return super().get_context_data(**kwargs)

    def form_valid(self, form):
        item_formset = self.get_item_formset(form.instance)

        if not item_formset.is_valid():
            return self.render_to_response(self.get_context_data(form=form, item_formset=item_formset))

        with transaction.atomic():
            self.object = form.save()
            item_formset.save()

        return HttpResponseRedirect(self.get_success_url())

    def form_invalid(self, form):
        # Validate the rows too, so their errors are shown alongside the order's.
        item_formset = self.get_item_formset(form.instance)
        item_formset.is_valid()

        return self.render_to_response(self.get_context_data(form=form, item_formset=item_formset))


class OrderCreateView(OrderItemsMixin, CreateView):
    model = Order
    form_class = OrderForm
    template_name = 'orders/orders_form.html'
    success_url = reverse_lazy('orders_list')


class OrderUpdateView(OrderItemsMixin, UpdateView):
    model = Order
    form_class = OrderUpdateForm
    template_name = 'orders/orders_form.html'
    success_url = reverse_lazy('orders_list')


class OrderDeleteView(DeleteView):
    model = Order
    template_name = 'orders/order_confirm_delete.html'
    success_url = reverse_lazy('orders_list')
    context_object_name = 'order'
