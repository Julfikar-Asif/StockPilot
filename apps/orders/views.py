from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)

from apps.inventory.services import InsufficientAvailableStock
from apps.orders.models import Order
from apps.orders.serializers import OrderCreateSerializer, OrderReadSerializer
from apps.orders.services import (
    InvalidOrderTransition,
    UnavailableProduct,
    cancel_order,
    fulfill_order,
)
from apps.roles import IsManager, IsManagerOrStaff, IsStaff, MANAGER_GROUP, has_role


@extend_schema_view(
    retrieve=extend_schema(
        parameters=[
            OpenApiParameter("id", int, OpenApiParameter.PATH),
        ],
    ),
)
class OrderViewSet(ModelViewSet):
    queryset = Order.objects.none()
    http_method_names = ["get", "post", "head", "options"]
    permission_classes = [IsManagerOrStaff]

    def get_queryset(self):
        orders = Order.objects.select_related("created_by").prefetch_related("items")
        if not has_role(self.request.user, MANAGER_GROUP):
            orders = orders.filter(created_by=self.request.user)
        return orders

    def get_serializer_class(self):
        if self.action == "create":
            return OrderCreateSerializer
        return OrderReadSerializer

    def get_permissions(self):
        permission_class = IsStaff if self.action == "create" else IsManagerOrStaff
        return [permission_class()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order = serializer.save()
        except InsufficientAvailableStock:
            return Response(
                {"detail": "There is not enough available stock for this order."},
                status=status.HTTP_409_CONFLICT,
            )
        except UnavailableProduct:
            return Response(
                {"detail": "An order product is unknown, inactive, or has no stock balance."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            OrderReadSerializer(order, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )


class OrderTransitionView(APIView):
    permission_classes = [IsManager]

    def transition(self, order_id, user):
        raise NotImplementedError

    @extend_schema(
        tags=["Orders"],
        request=None,
        responses={
            200: OrderReadSerializer,
            404: OpenApiResponse(description="Order not found."),
            409: OpenApiResponse(description="Order is not in the placed state."),
        },
    )
    def post(self, request, pk):
        try:
            order = self.transition(order_id=pk, user=request.user)
        except Order.DoesNotExist:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        except InvalidOrderTransition:
            return Response(
                {"detail": "Only a placed order can be fulfilled or cancelled."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(OrderReadSerializer(order).data)


class OrderCancelView(OrderTransitionView):
    def transition(self, order_id, user):
        return cancel_order(order_id=order_id, user=user)


class OrderFulfillView(OrderTransitionView):
    def transition(self, order_id, user):
        return fulfill_order(order_id=order_id)
