from rest_framework import serializers

from apps.inventory.models import StockBalance, StockMovement


class StockBalanceSerializer(serializers.ModelSerializer):
    product_id = serializers.IntegerField(read_only=True)
    sku = serializers.CharField(source="product.sku", read_only=True)
    name = serializers.CharField(source="product.name", read_only=True)
    available_stock = serializers.IntegerField(source="quantity", read_only=True)
    reorder_level = serializers.IntegerField(source="product.reorder_level", read_only=True)

    class Meta:
        model = StockBalance
        fields = ["product_id", "sku", "name", "available_stock", "reorder_level"]


class StockChangeSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField()
    reason = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)


class StockMovementSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    created_by = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "product_id",
            "product_sku",
            "movement_type",
            "quantity_change",
            "reason",
            "created_by",
            "created_at",
        ]
        read_only_fields = fields
