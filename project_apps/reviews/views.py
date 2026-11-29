from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import CreateView, DeleteView, UpdateView

from project_apps.accounts.mixins import OwnerOrPermissionMixin
from project_apps.menu.models import Dish
from project_apps.reviews.forms import ReviewForm
from project_apps.reviews.models import Review


class ReviewSuccessUrlMixin:
    def get_success_url(self):
        return reverse('dish_detail', args=[self.object.dish_id])


class ReviewCreateView(LoginRequiredMixin, ReviewSuccessUrlMixin, SuccessMessageMixin, CreateView):
    model = Review
    form_class = ReviewForm
    template_name = 'reviews/review_form.html'
    success_message = 'Thank you for your review!'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()

        self.dish = get_object_or_404(Dish, pk=kwargs['dish_pk'])

        # Checked here because the form has no author or dish field, so form
        # validation skips the one-review-per-dish constraint.
        existing_review = Review.objects.filter(author=request.user, dish=self.dish).first()

        if existing_review:
            messages.info(request, 'You have already reviewed this dish. You can edit your review here.')
            return redirect('review_update', pk=existing_review.pk)

        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        kwargs['dish'] = self.dish

        return super().get_context_data(**kwargs)

    def form_valid(self, form):
        form.instance.author = self.request.user
        form.instance.dish = self.dish

        return super().form_valid(form)


class ReviewUpdateView(OwnerOrPermissionMixin, ReviewSuccessUrlMixin, SuccessMessageMixin, UpdateView):
    owner_field = 'author'
    # No group has this permission: Managers moderate reviews by deleting them, not by editing.
    all_objects_permission = 'reviews.change_review'
    queryset = Review.objects.select_related('dish')
    form_class = ReviewForm
    template_name = 'reviews/review_form.html'
    success_message = 'Your review was updated.'

    def get_context_data(self, **kwargs):
        kwargs['dish'] = self.object.dish

        return super().get_context_data(**kwargs)


class ReviewDeleteView(OwnerOrPermissionMixin, ReviewSuccessUrlMixin, SuccessMessageMixin, DeleteView):
    owner_field = 'author'
    all_objects_permission = 'reviews.delete_review'
    queryset = Review.objects.select_related('dish', 'author')
    template_name = 'reviews/review_confirm_delete.html'
    context_object_name = 'review'
    success_message = 'The review was deleted.'
