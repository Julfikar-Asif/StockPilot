from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import OpenApiResponse, extend_schema

from apps.insights.services import (
    SummaryGenerationUnavailable,
    generate_low_stock_summary,
)
from apps.insights.serializers import LowStockSummarySerializer
from apps.inventory.services import get_low_stock_balances
from apps.roles import IsManager
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page



class LowStockSummaryView(APIView):
    permission_classes = [IsManager]

    @method_decorator(cache_page(60 * 5))  # cache the response for 5 minutes
    @extend_schema(
        tags=["Insights"],
        responses={
            200: LowStockSummarySerializer,
            503: OpenApiResponse(description="Gemini summary generation is unavailable."),
        },
    )
    def get(self, request):
        products = [
            {
                "product_id": balance.product_id,
                "sku": balance.product.sku,
                "name": balance.product.name,
                "available_stock": balance.quantity,
                "reorder_level": balance.product.reorder_level,
            }
            for balance in get_low_stock_balances()
        ]

        try:
            summary = generate_low_stock_summary(products)
        except SummaryGenerationUnavailable as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Keep database facts authoritative; generated prose is supplementary.
        return Response(
            {
                "low_stock_count": len(products),
                "products": products,
                "summary": summary,
            }
        )
