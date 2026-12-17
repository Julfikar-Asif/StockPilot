from rest_framework import serializers

from apps.catalog.models import Product
from apps.inventory.services import create_product


class ProductSerializer(serializers.ModelSerializer):
    available_stock = serializers.IntegerField(
        source="stock_balance.quantity",
        read_only=True,
    )

    class Meta:
        model = Product
        fields = [
            "id",
            "sku",
            "name",
            "unit_price",
            "reorder_level",
            "is_active",
            "available_stock",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "available_stock", "created_at", "updated_at"]

    def create(self, validated_data):
        return create_product(product_data=validated_data)
