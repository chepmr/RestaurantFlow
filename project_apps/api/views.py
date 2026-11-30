from django.db.models import Avg, Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import BasePermission, DjangoModelPermissionsOrAnonReadOnly, IsAuthenticated
from rest_framework.response import Response

from project_apps.api.serializers import DishSerializer, OrderSerializer
from project_apps.menu.models import Dish
from project_apps.orders.models import Order


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = 'The request conflicts with the current state of the object.'
    default_code = 'conflict'


class CanChangeOrders(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm('orders.change_order')


def dishes_with_ratings():
    return Dish.objects.prefetch_related('allergens').annotate(
        average_rating=Avg('reviews__rating'),
        reviews_count=Count('reviews'),
    )


class DishViewSet(viewsets.ModelViewSet):
    """The menu. Anyone may read it; changes need the matching dish permission."""

    serializer_class = DishSerializer
    permission_classes = [DjangoModelPermissionsOrAnonReadOnly]

    def get_queryset(self):
        queryset = dishes_with_ratings()
        category = self.request.query_params.get('category')

        if category:
            return queryset.filter(category=category)

        return queryset

    def perform_create(self, serializer):
        super().perform_create(serializer)
        self.reload_with_ratings(serializer)

    def perform_update(self, serializer):
        super().perform_update(serializer)
        self.reload_with_ratings(serializer)

    def reload_with_ratings(self, serializer):
        # The saved instance has no rating annotations, so the response would leave those fields out.
        serializer.instance = dishes_with_ratings().get(pk=serializer.instance.pk)

    def perform_destroy(self, instance):
        if instance.orders.exists():
            raise Conflict('This dish is included in ongoing orders and cannot be deleted.')

        super().perform_destroy(instance)


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    """Orders. Customers see only their own; staff with view_order see all."""

    serializer_class = OrderSerializer

    def get_queryset(self):
        queryset = Order.objects.select_related('table', 'customer').prefetch_related('items__dish')

        # Same rule as the order pages (OwnerOrPermissionMixin).
        if self.request.user.has_perm('orders.view_order'):
            return queryset

        return queryset.filter(customer=self.request.user)

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated, CanChangeOrders])
    def advance(self, request, pk=None):
        """Moves the order to its next status. Send the status your screen shows as "status"."""
        order = self.get_object()
        shown_status = request.data.get('status')

        if shown_status not in Order.Status.values:
            raise ValidationError({'status': ['Send the status the order currently shows.']})

        if order.next_status is None:
            raise Conflict(f'Order #{order.pk} is already served.')

        if not order.advance(shown_status):
            raise Conflict(f'Order #{order.pk} was already updated. Its current status is {order.get_status_display()}.')

        return Response(self.get_serializer(order).data)
