
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from project_apps.accounts.mixins import OwnerOrPermissionMixin
from project_apps.common.background import enqueue_on_commit
from project_apps.reservations.forms import TableForm, ReservationForm, ReservationUpdateForm
from project_apps.reservations.models import Table, Reservation
from project_apps.reservations.tasks import send_reservation_confirmation
from django.contrib import messages
from django.shortcuts import redirect


class TableListView(ListView):
    model = Table
    template_name = 'reservations/for_table/table_list.html'
    context_object_name = 'tables'
    paginate_by = 10
    ordering = ['number']

class TableDetailView(DetailView):
    model = Table
    template_name = 'reservations/for_table/table_detail.html'
    context_object_name = 'table'

class TableCreateView(PermissionRequiredMixin, CreateView):
    permission_required = 'reservations.add_table'
    model = Table
    form_class = TableForm
    template_name = 'reservations/for_table/table_form.html'
    success_url = reverse_lazy('table_list')




class TableUpdateView(PermissionRequiredMixin, UpdateView):
    permission_required = 'reservations.change_table'
    model = Table
    form_class = TableForm
    template_name = 'reservations/for_table/table_form.html'
    success_url = reverse_lazy('table_list')

    def form_valid(self, form):
        old_in_service = Table.objects.get(pk=self.object.pk).in_service
        going_out_of_service = (old_in_service and not form.cleaned_data['in_service'])
        has_reservations = going_out_of_service and self.object.reservations.active().exists()

        response = super().form_valid(form)

        if has_reservations:
            messages.warning(self.request,'This table has active or upcoming reservations. ''Please review them and assign another table if necessary.')

        return response



class TableDeleteView(PermissionRequiredMixin, DeleteView):
    permission_required = 'reservations.delete_table'
    model = Table
    template_name = 'reservations/for_table/table_confirm_delete.html'
    success_url = reverse_lazy('table_list')
    context_object_name = 'table'

    def has_active_reservations(self):
        return self.object.reservations.active().exists()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context['has_active_reservations'] = self.has_active_reservations()
        context['has_orders'] = self.object.orders.exists()

        return context

    def form_valid(self, form):
        if self.object.orders.exists():
            messages.error(self.request,'This table has existing orders and cannot be deleted.')
            return redirect('table_detail', pk=self.object.pk)

        if self.has_active_reservations():
            messages.error(self.request,'This table has an active or upcoming reservation and cannot be deleted.')
            return redirect('table_detail', pk=self.object.pk)

        return super().form_valid(form)


class ReservationListView(OwnerOrPermissionMixin, ListView):
    all_objects_permission = 'reservations.view_reservation'
    model = Reservation
    template_name = 'reservations/for_reservation/reservation_list.html'
    context_object_name = 'reservations'
    paginate_by = 10
    ordering = ['date', 'time']


class ReservationDetailView(OwnerOrPermissionMixin, DetailView):
    all_objects_permission = 'reservations.view_reservation'
    model = Reservation
    template_name = 'reservations/for_reservation/reservation_detail.html'
    context_object_name = 'reservation'


class ReservationCreateView(LoginRequiredMixin, CreateView):
    model = Reservation
    form_class = ReservationForm
    template_name = 'reservations/for_reservation/reservation_form.html'
    success_url = reverse_lazy('reservation_list')

    def books_for_guest(self):
        # Staff book phone and walk-in guests, so their bookings are not linked to their own account.
        return self.request.user.has_perm('reservations.view_reservation')

    def get_initial(self):
        initial = super().get_initial()

        if not self.books_for_guest():
            initial['customer_name'] = self.request.user.get_full_name()
            initial['phone_number'] = self.request.user.phone_number

        return initial

    def form_valid(self, form):
        if not self.books_for_guest():
            form.instance.customer = self.request.user

        response = super().form_valid(form)

        if self.object.customer:
            enqueue_on_commit(send_reservation_confirmation, self.object.pk)

        return response


class ReservationUpdateView(OwnerOrPermissionMixin, UpdateView):
    all_objects_permission = 'reservations.change_reservation'
    model = Reservation
    template_name = 'reservations/for_reservation/reservation_form.html'
    success_url = reverse_lazy('reservation_list')

    def get_form_class(self):
        # Only staff change the status; customers edit the booking details of their own reservation.
        return ReservationUpdateForm if self.can_access_all() else ReservationForm


class ReservationDeleteView(OwnerOrPermissionMixin, DeleteView):
    all_objects_permission = 'reservations.delete_reservation'
    model = Reservation
    template_name = 'reservations/for_reservation/reservation_confirm_delete.html'
    success_url = reverse_lazy('reservation_list')
    context_object_name = 'reservation'