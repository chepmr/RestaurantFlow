from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from project_apps.accounts.mixins import OwnerOrPermissionMixin
from project_apps.orders.forms import OrderItemFormSet, OrderUpdateForm, OrderForm
from project_apps.orders.models import Order
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView, View


class OrderListView(OwnerOrPermissionMixin, ListView):
    all_objects_permission = 'orders.view_order'
    queryset = Order.objects.select_related('table').prefetch_related('items')
    template_name = 'orders/orders_list.html'
    context_object_name = 'orders'
    paginate_by = 10
    ordering = ['-created_at']


class OrderDetailView(OwnerOrPermissionMixin, DetailView):
    all_objects_permission = 'orders.view_order'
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


class OrderCreateView(LoginRequiredMixin, OrderItemsMixin, CreateView):
    model = Order
    form_class = OrderForm
    template_name = 'orders/orders_form.html'
    success_url = reverse_lazy('orders_list')

    def form_valid(self, form):
        # Staff take orders for walk-in guests, so those orders are not linked to their own account.
        if not self.request.user.has_perm('orders.view_order'):
            form.instance.customer = self.request.user

        return super().form_valid(form)


class OrderUpdateView(PermissionRequiredMixin, OrderItemsMixin, UpdateView):
    permission_required = 'orders.change_order'
    model = Order
    form_class = OrderUpdateForm
    template_name = 'orders/orders_form.html'
    success_url = reverse_lazy('orders_list')


class OrderDeleteView(OwnerOrPermissionMixin, DeleteView):
    all_objects_permission = 'orders.delete_order'
    model = Order
    template_name = 'orders/order_confirm_delete.html'
    success_url = reverse_lazy('orders_list')
    context_object_name = 'order'

    def can_delete(self):
        # Customers may cancel their own order only before the kitchen starts on it.
        return self.can_access_all() or self.object.status == Order.Status.PENDING

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context['can_delete'] = self.can_delete()

        return context

    def form_valid(self, form):
        if not self.can_delete():
            messages.error(self.request, 'The kitchen has already started on this order, so it can no longer be cancelled.')
            return redirect('order_detail', pk=self.object.pk)

        return super().form_valid(form)


class KitchenBoardView(PermissionRequiredMixin, ListView):
    permission_required = 'orders.change_order'
    queryset = (
        Order.objects.exclude(status=Order.Status.SERVED)
        .select_related('table')
        .prefetch_related('items__dish')
    )
    template_name = 'orders/kitchen_board.html'
    context_object_name = 'orders'
    ordering = ['created_at']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context['columns'] = [
            (status, [order for order in context['orders'] if order.status == status])
            for status in Order.Status
            if status != Order.Status.SERVED
        ]

        return context


class OrderAdvanceStatusView(PermissionRequiredMixin, View):
    permission_required = 'orders.change_order'
    http_method_names = ['post']

    def post(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        next_status = order.next_status

        # Updates only while the order still has the status the board showed, so a
        # second click on a stale board cannot move the order on by an extra step.
        updated = next_status is not None and Order.objects.filter(
            pk=order.pk,
            status=request.POST.get('status'),
        ).update(status=next_status)

        if updated:
            messages.success(request, f'Order #{order.pk} is now {next_status.label}.')
        else:
            messages.warning(request, f'Order #{order.pk} was already updated. The board shows its current status.')

        return redirect('kitchen_board')
