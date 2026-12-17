from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.orders.views import OrderCancelView, OrderFulfillView, OrderViewSet

router = DefaultRouter()
router.register("orders", OrderViewSet, basename="order")

urlpatterns = [
    *router.urls,
    path("orders/<int:pk>/cancel/", OrderCancelView.as_view(), name="order-cancel"),
    path("orders/<int:pk>/fulfill/", OrderFulfillView.as_view(), name="order-fulfill"),
]
