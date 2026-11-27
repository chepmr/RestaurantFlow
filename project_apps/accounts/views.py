from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, UpdateView

from project_apps.accounts.forms import LoginForm, ProfileEditForm, RegisterForm
from project_apps.accounts.models import AppUser


class CurrentUserMixin(LoginRequiredMixin):
    """Profile views always work on the logged-in user, never on a pk from the URL."""

    model = AppUser

    def get_object(self, queryset=None):
        # A fresh instance, so a failed edit does not alter request.user,
        # which the navigation bar displays.
        return self.get_queryset().get(pk=self.request.user.pk)


class RegisterView(CreateView):
    model = AppUser
    form_class = RegisterForm
    template_name = 'accounts/register.html'
    success_url = reverse_lazy('profile_detail')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('home')

        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, f'Welcome to RestaurantFlow, {self.object.display_name}!')

        return response


class AppLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True


class ProfileDetailView(CurrentUserMixin, DetailView):
    template_name = 'accounts/profile_detail.html'
    context_object_name = 'profile_user'


class ProfileEditView(CurrentUserMixin, SuccessMessageMixin, UpdateView):
    form_class = ProfileEditForm
    template_name = 'accounts/profile_form.html'
    success_url = reverse_lazy('profile_detail')
    success_message = 'Your profile was updated.'


class ProfileDeleteView(CurrentUserMixin, DeleteView):
    template_name = 'accounts/profile_confirm_delete.html'
    success_url = reverse_lazy('home')
    context_object_name = 'profile_user'

    def form_valid(self, form):
        logout(self.request)
        response = super().form_valid(form)
        messages.success(self.request, 'Your account was deleted.')

        return response
