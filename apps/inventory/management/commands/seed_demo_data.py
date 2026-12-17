from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F

from apps.catalog.demo_data import demo_product_specs, get_demo_manager
from apps.catalog.models import Product
from apps.inventory.models import MovementType, StockBalance
from apps.inventory.services import change_available_stock


class Command(BaseCommand):
    help = "Create or restore 100 synthetic StockPilot demo products."

    def handle(self, *args, **options):
        manager = get_demo_manager()
        if manager is None:
            raise CommandError(
                "Create a superuser or assign a user to the Manager group before seeding."
            )

        specs = list(demo_product_specs())
        demo_skus = [spec["sku"] for spec in specs]
        created_count = 0
        with transaction.atomic():
            for spec in specs:
                product_data = {
                    key: value
                    for key, value in spec.items()
                    if key not in {"sku", "initial_stock"}
                }
                product, created = Product.objects.get_or_create(
                    sku=spec["sku"],
                    defaults=product_data,
                )
                if created:
                    created_count += 1
                else:
                    changed_fields = [
                        field
                        for field, value in product_data.items()
                        if getattr(product, field) != value
                    ]
                    if changed_fields:
                        for field in changed_fields:
                            setattr(product, field, product_data[field])
                        product.save(update_fields=[*changed_fields, "updated_at"])

                balance, _ = StockBalance.objects.get_or_create(product=product)
                quantity_change = spec["initial_stock"] - balance.quantity
                if quantity_change:
                    movement_type = (
                        MovementType.RECEIPT
                        if quantity_change > 0
                        else MovementType.ADJUSTMENT
                    )
                    change_available_stock(
                        product_id=product.id,
                        quantity_change=quantity_change,
                        movement_type=movement_type,
                        reason=f"Demo seed baseline for {product.sku}",
                        user=manager,
                    )

        low_stock_count = StockBalance.objects.filter(
            product__sku__in=demo_skus,
            product__is_active=True,
            quantity__lte=F("product__reorder_level"),
        ).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Ready: 100 synthetic products; "
                f"{low_stock_count} are at or below reorder level. "
                f"Created {created_count} new products."
            )
        )
