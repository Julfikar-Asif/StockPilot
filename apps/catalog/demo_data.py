from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Q

from apps.roles import MANAGER_GROUP


DEMO_SKU_PREFIX = "SPDEMO-"
DEMO_PRODUCT_COUNT = 100


def demo_product_specs():
    for index in range(1, DEMO_PRODUCT_COUNT + 1):
        reorder_level = 3 + index % 8
        # Include below-threshold, exactly-at-threshold, and above-threshold examples.
        if index % 10 == 0:
            initial_stock = reorder_level - 1
        elif index % 10 == 5:
            initial_stock = reorder_level
        else:
            initial_stock = reorder_level + 12 + index % 5

        yield {
            "sku": f"{DEMO_SKU_PREFIX}{index:03d}",
            "name": f"Synthetic product {index:03d}",
            "unit_price": Decimal(f"{(index * 37 % 991) + 10}.00"),
            "reorder_level": reorder_level,
            "is_active": True,
            "initial_stock": initial_stock,
        }


def get_demo_manager():
    user_model = get_user_model()
    return (
        user_model.objects.filter(is_active=True)
        .filter(Q(is_superuser=True) | Q(groups__name=MANAGER_GROUP))
        .order_by("id")
        .first()
    )
