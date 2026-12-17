from django.db import transaction
from django.db.models import F

from apps.catalog.models import Product
from apps.inventory.models import MovementType, StockBalance, StockMovement


class InsufficientAvailableStock(Exception):
    pass


def get_low_stock_balances():
    return (
        StockBalance.objects.select_related("product")
        .filter(
            product__is_active=True,
            quantity__lte=F("product__reorder_level"),
        )
        .order_by("product__sku")
    )


@transaction.atomic
def create_product(*, product_data):
    product = Product.objects.create(**product_data)
    StockBalance.objects.create(product=product)
    return product


@transaction.atomic
def change_available_stock(*, product_id, quantity_change, movement_type, reason, user):
    balance = StockBalance.objects.select_for_update().get(product_id=product_id)

    if movement_type == MovementType.RECEIPT and quantity_change <= 0:
        raise ValueError("A stock receipt must increase available stock.")
    if movement_type == MovementType.ADJUSTMENT and quantity_change == 0:
        raise ValueError("A stock adjustment must change available stock.")

    new_quantity = balance.quantity + quantity_change
    if new_quantity < 0:
        raise InsufficientAvailableStock

    # Lock the balance so concurrent stock changes cannot validate against stale quantities.
    balance.quantity = new_quantity
    balance.save(update_fields=["quantity"])
    return StockMovement.objects.create(
        product_id=product_id,
        movement_type=movement_type,
        quantity_change=quantity_change,
        reason=reason,
        created_by=user,
    )
