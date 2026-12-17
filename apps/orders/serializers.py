from rest_framework import serializers

from apps.orders.models import Order, OrderItem
from apps.orders.services import place_order


class OrderItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)


class OrderCreateSerializer(serializers.Serializer):
    items = OrderItemInputSerializer(many=True, allow_empty=False)

    def validate_items(self, items):
        product_ids = [item["product_id"] for item in items]
        if len(product_ids) != len(set(product_ids)):
            raise serializers.ValidationError(
                "Each product may appear only once in an order."
            )
        return items

    def create(self, validated_data):
        return place_order(
            items=validated_data["items"],
            user=self.context["request"].user,
        )


class OrderItemReadSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="sku_snapshot", read_only=True)
    name = serializers.CharField(source="name_snapshot", read_only=True)

    class Meta:
        model = OrderItem
        fields = ["product_id", "sku", "name", "quantity", "unit_price"]


class OrderReadSerializer(serializers.ModelSerializer):
    created_by = serializers.CharField(source="created_by.username", read_only=True)
    items = OrderItemReadSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "reference",
            "status",
            "created_by",
            "created_at",
            "updated_at",
            "items",
        ]
