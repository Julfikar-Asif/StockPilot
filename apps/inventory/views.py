from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import OpenApiResponse, extend_schema

from apps.inventory.models import MovementType, StockBalance, StockMovement
from apps.inventory.serializers import (
    StockBalanceSerializer,
    StockChangeSerializer,
    StockMovementSerializer,
)
from apps.inventory.services import (
    InsufficientAvailableStock,
    change_available_stock,
    get_low_stock_balances,
)
from apps.roles import IsManager, IsManagerOrStaff, MANAGER_GROUP, has_role


class StockListView(APIView):
    permission_classes = [IsManagerOrStaff]

    @extend_schema(tags=["Stock"], responses=StockBalanceSerializer(many=True))
    def get(self, request):
        balances = StockBalance.objects.select_related("product").order_by("product__sku")
        if not has_role(request.user, MANAGER_GROUP):
            balances = balances.filter(product__is_active=True)
        return Response(StockBalanceSerializer(balances, many=True).data)


class LowStockListView(APIView):
    permission_classes = [IsManagerOrStaff]

    @extend_schema(tags=["Stock"], responses=StockBalanceSerializer(many=True))
    def get(self, request):
        balances = get_low_stock_balances()
        return Response(StockBalanceSerializer(balances, many=True).data)


class StockMovementListView(APIView):
    permission_classes = [IsManager]

    @extend_schema(tags=["Stock"], responses=StockMovementSerializer(many=True))
    def get(self, request):
        movements = StockMovement.objects.select_related("product", "created_by")
        return Response(StockMovementSerializer(movements, many=True).data)


class StockChangeView(APIView):
    permission_classes = [IsManager]
    movement_type = None

    @extend_schema(
        tags=["Stock"],
        request=StockChangeSerializer,
        responses={
            201: StockMovementSerializer,
            400: OpenApiResponse(description="Invalid stock change."),
            404: OpenApiResponse(description="Product or stock balance not found."),
            409: OpenApiResponse(description="Available stock cannot become negative."),
        },
    )
    def post(self, request):
        serializer = StockChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            movement = change_available_stock(
                product_id=data["product_id"],
                quantity_change=data["quantity"],
                movement_type=self.movement_type,
                reason=data["reason"],
                user=request.user,
            )
        except StockBalance.DoesNotExist:
            return Response(
                {"detail": "Product was not found or has no available stock balance."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except InsufficientAvailableStock:
            return Response(
                {"detail": "The adjustment would make available stock negative."},
                status=status.HTTP_409_CONFLICT,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            StockMovementSerializer(movement).data,
            status=status.HTTP_201_CREATED,
        )


class StockReceiptView(StockChangeView):
    movement_type = MovementType.RECEIPT


class StockAdjustmentView(StockChangeView):
    movement_type = MovementType.ADJUSTMENT
