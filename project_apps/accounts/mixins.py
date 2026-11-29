from django.contrib.auth.mixins import LoginRequiredMixin


class OwnerOrPermissionMixin(LoginRequiredMixin):
    """
    Limits the queryset to the logged-in user's own objects unless they hold
    all_objects_permission. Other users' objects are then not found (404).
    """

    owner_field = 'customer'
    all_objects_permission = None

    def can_access_all(self):
        return self.request.user.has_perm(self.all_objects_permission)

    def get_queryset(self):
        queryset = super().get_queryset()

        if self.can_access_all():
            return queryset

        return queryset.filter(**{self.owner_field: self.request.user})
