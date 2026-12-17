from django.urls import path

from apps.insights.views import LowStockSummaryView

urlpatterns = [
    path(
        "insights/low-stock-summary/",
        LowStockSummaryView.as_view(),
        name="low-stock-summary",
    ),
]
