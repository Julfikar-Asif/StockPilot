from django.urls import path

from apps.inventory.views import (
    LowStockListView,
    StockAdjustmentView,
    StockListView,
    StockMovementListView,
    StockReceiptView,
)

urlpatterns = [
    path("stock/", StockListView.as_view(), name="stock-list"),
    path("stock/low-stock/", LowStockListView.as_view(), name="stock-low-stock"),
    path("stock/receipts/", StockReceiptView.as_view(), name="stock-receipt"),
    path("stock/adjustments/", StockAdjustmentView.as_view(), name="stock-adjustment"),
    path("stock/movements/", StockMovementListView.as_view(), name="stock-movements"),
]
