from rest_framework import serializers

from project_apps.menu.models import Allergen, Dish
from project_apps.orders.models import Order, OrderItem


class DishSerializer(serializers.ModelSerializer):
    allergens = serializers.SlugRelatedField(
        many=True,
        slug_field='name',
        queryset=Allergen.objects.all(),
        required=False,
    )
    # Filled by DishViewSet's queryset annotations.
    average_rating = serializers.FloatField(read_only=True)
    reviews_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Dish
        fields = [
            'id', 'name', 'category', 'description', 'price', 'is_available',
            'allergens', 'average_rating', 'reviews_count',
        ]


class OrderItemSerializer(serializers.ModelSerializer):
    dish_name = serializers.CharField(source='dish.name', read_only=True)
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = ['dish', 'dish_name', 'quantity', 'unit_price', 'line_total']


class OrderSerializer(serializers.ModelSerializer):
    table = serializers.IntegerField(source='table.number', read_only=True)
    customer = serializers.StringRelatedField()
    items = OrderItemSerializer(many=True, read_only=True)
    total_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Order
        fields = ['id', 'table', 'customer', 'status', 'notes', 'created_at', 'items', 'total_price']
