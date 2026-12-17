from rest_framework import serializers

from apps.inventory.serializers import StockBalanceSerializer


class LowStockSummarySerializer(serializers.Serializer):
    low_stock_count = serializers.IntegerField()
    products = StockBalanceSerializer(many=True)
    summary = serializers.CharField()
