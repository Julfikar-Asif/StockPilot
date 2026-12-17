from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.catalog.demo_data import demo_product_specs, get_demo_manager
from apps.catalog.models import Product
from apps.inventory.models import MovementType, StockBalance
from apps.inventory.services import change_available_stock


class Command(BaseCommand):
    help = "Zero and deactivate synthetic demo products without deleting their history."

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Confirm that the synthetic demo products should be reset.",
        )

    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError("No changes made. Re-run with --confirm to reset demo data.")

        demo_skus = [spec["sku"] for spec in demo_product_specs()]
        products = list(Product.objects.filter(sku__in=demo_skus).order_by("sku"))
        manager = get_demo_manager()
        if products and manager is None:
            raise CommandError(
                "A superuser or Manager is required to record the reset stock adjustments."
            )

        reset_count = 0
        with transaction.atomic():
            for product in products:
                balance = StockBalance.objects.filter(product=product).first()
                if balance and balance.quantity:
                    change_available_stock(
                        product_id=product.id,
                        quantity_change=-balance.quantity,
                        movement_type=MovementType.ADJUSTMENT,
                        reason=f"Demo data reset for {product.sku}",
                        user=manager,
                    )
                if product.is_active:
                    product.is_active = False
                    product.save(update_fields=["is_active", "updated_at"])
                    reset_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Reset {reset_count} demo products. Products and audit/order history were preserved."
            )
        )
