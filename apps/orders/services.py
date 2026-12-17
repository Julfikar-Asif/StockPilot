from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction

from apps.catalog.models import Product
from apps.inventory.models import MovementType, StockBalance, StockMovement
from apps.inventory.services import InsufficientAvailableStock
from apps.orders.models import Order, OrderItem, OrderStatus


class UnavailableProduct(Exception):
    pass


class InvalidOrderTransition(Exception):
    pass


@transaction.atomic
def place_order(*, items: list[dict[str, int]], user: AbstractBaseUser) -> Order:
    product_ids = [item["product_id"] for item in items]
    # Lock rows in a stable order before checking quantities to prevent concurrent overselling.
    products = {
        product.pk: product
        for product in Product.objects.select_for_update()
        .filter(pk__in=product_ids)
        .order_by("pk")
    }
    if len(products) != len(product_ids) or any(
        not product.is_active for product in products.values()
    ):
        raise UnavailableProduct

    balances = {
        balance.product_id: balance
        for balance in StockBalance.objects.select_for_update()
        .filter(product_id__in=product_ids)
        .order_by("product_id")
    }
    if len(balances) != len(product_ids):
        raise UnavailableProduct

    for item in items:
        if balances[item["product_id"]].quantity < item["quantity"]:
            raise InsufficientAvailableStock

    order = Order.objects.create(created_by=user)
    order_items = []
    for item in items:
        product = products[item["product_id"]]
        order_items.append(
            OrderItem(
                order=order,
                product=product,
                sku_snapshot=product.sku,
                name_snapshot=product.name,
                quantity=item["quantity"],
                unit_price=product.unit_price,
            )
        )
    OrderItem.objects.bulk_create(order_items)

    for item in items:
        product_id = item["product_id"]
        quantity = item["quantity"]
        balance = balances[product_id]
        balance.quantity -= quantity
        balance.save(update_fields=["quantity"])
        StockMovement.objects.create(
            product_id=product_id,
            movement_type=MovementType.RESERVATION,
            quantity_change=-quantity,
            reason=f"Order {order.reference} placed",
            created_by=user,
        )

    return order


@transaction.atomic
def cancel_order(*, order_id: int, user: AbstractBaseUser) -> Order:
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status != OrderStatus.PLACED:
        raise InvalidOrderTransition

    items = list(order.items.order_by("product_id"))
    product_ids = [item.product_id for item in items]
    balances = {
        balance.product_id: balance
        for balance in StockBalance.objects.select_for_update()
        .filter(product_id__in=product_ids)
        .order_by("product_id")
    }
    if len(balances) != len(product_ids):
        raise StockBalance.DoesNotExist

    for item in items:
        balance = balances[item.product_id]
        balance.quantity += item.quantity
        balance.save(update_fields=["quantity"])
        StockMovement.objects.create(
            product_id=item.product_id,
            movement_type=MovementType.RELEASE,
            quantity_change=item.quantity,
            reason=f"Order {order.reference} cancelled",
            created_by=user,
        )

    order.status = OrderStatus.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    return order


@transaction.atomic
def fulfill_order(*, order_id: int) -> Order:
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status != OrderStatus.PLACED:
        raise InvalidOrderTransition

    order.status = OrderStatus.FULFILLED
    order.save(update_fields=["status", "updated_at"])
    return order
