from io import StringIO

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import F
from django.test import TestCase

from apps.catalog.models import Product
from apps.inventory.models import MovementType, StockBalance, StockMovement
from apps.orders.models import Order, OrderItem
from apps.roles import MANAGER_GROUP


class DemoDataCommandTests(TestCase):
    def setUp(self):
        manager_group, _ = Group.objects.get_or_create(name=MANAGER_GROUP)
        self.manager = User.objects.create_user(username="demo-manager")
        self.manager.groups.add(manager_group)

    def test_seed_creates_one_hundred_audited_synthetic_products_idempotently(self):
        output = StringIO()
        call_command("seed_demo_data", stdout=output)
        first_movement_count = StockMovement.objects.count()

        call_command("seed_demo_data", stdout=StringIO())

        demo_products = Product.objects.filter(sku__startswith="SPDEMO-")
        self.assertEqual(demo_products.count(), 100)
        self.assertEqual(first_movement_count, 100)
        self.assertEqual(StockMovement.objects.count(), first_movement_count)
        self.assertEqual(
            StockMovement.objects.filter(movement_type=MovementType.RECEIPT).count(),
            100,
        )
        self.assertIn("20 are at or below reorder level", output.getvalue())
        self.assertEqual(
            StockBalance.objects.filter(
                product__sku__startswith="SPDEMO-",
                quantity__lte=F("product__reorder_level"),
                product__is_active=True,
            ).count(),
            20,
        )

    def test_reset_requires_confirmation_and_preserves_audited_history(self):
        call_command("seed_demo_data", stdout=StringIO())
        product = Product.objects.get(sku="SPDEMO-001")
        order = Order.objects.create(created_by=self.manager)
        OrderItem.objects.create(
            order=order,
            product=product,
            sku_snapshot=product.sku,
            name_snapshot=product.name,
            quantity=1,
            unit_price=product.unit_price,
        )
        original_movement_count = StockMovement.objects.count()

        with self.assertRaises(CommandError):
            call_command("reset_demo_data", stdout=StringIO())
        self.assertEqual(
            StockBalance.objects.get(product=product).quantity,
            17,
        )

        call_command("reset_demo_data", confirm=True, stdout=StringIO())

        product.refresh_from_db()
        self.assertFalse(product.is_active)
        self.assertEqual(StockBalance.objects.get(product=product).quantity, 0)
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        self.assertEqual(StockMovement.objects.count(), original_movement_count + 100)
        self.assertEqual(
            StockMovement.objects.filter(movement_type=MovementType.ADJUSTMENT).count(),
            100,
        )

        call_command("seed_demo_data", stdout=StringIO())
        product.refresh_from_db()
        self.assertTrue(product.is_active)
        self.assertEqual(StockBalance.objects.get(product=product).quantity, 17)
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        self.assertEqual(StockMovement.objects.count(), original_movement_count + 200)
