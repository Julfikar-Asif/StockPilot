from rest_framework.viewsets import ModelViewSet

from apps.catalog.models import Product
from apps.catalog.serializers import ProductSerializer
from apps.roles import IsManager, IsManagerOrStaff, MANAGER_GROUP, has_role


class ProductViewSet(ModelViewSet):
    serializer_class = ProductSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        queryset = Product.objects.select_related("stock_balance")
        if not has_role(self.request.user, MANAGER_GROUP):
            queryset = queryset.filter(is_active=True)
        return queryset

    def get_permissions(self):
        permission_class = (
            IsManagerOrStaff
            if self.action in {"list", "retrieve"}
            else IsManager
        )
        return [permission_class()]
