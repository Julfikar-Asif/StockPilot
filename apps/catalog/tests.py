from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.catalog.models import Product
from apps.inventory.models import MovementType, StockBalance, StockMovement
from apps.roles import MANAGER_GROUP, STAFF_GROUP


class CatalogAndInventoryApiTests(APITestCase):
    def setUp(self):
        manager_group, _ = Group.objects.get_or_create(name=MANAGER_GROUP)
        staff_group, _ = Group.objects.get_or_create(name=STAFF_GROUP)
        self.manager = User.objects.create_user(username="manager", password="test-pass-123")
        self.manager.groups.add(manager_group)
        self.staff = User.objects.create_user(username="staff", password="test-pass-123")
        self.staff.groups.add(staff_group)

    def make_product(self, *, sku="SKU-1", is_active=True, quantity=0):
        product = Product.objects.create(
            sku=sku,
            name=f"Product {sku}",
            unit_price="12.50",
            reorder_level=2,
            is_active=is_active,
        )
        StockBalance.objects.create(product=product, quantity=quantity)
        return product

    def test_catalog_requires_authentication(self):
        response = self.client.get(reverse("product-list"))

        self.assertEqual(response.status_code, 401)

    def test_jwt_token_authenticates_staff_for_read_access(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": self.staff.username, "password": "test-pass-123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        catalog_response = self.client.get(reverse("product-list"))

        self.assertEqual(catalog_response.status_code, 200)

    def test_manager_creating_product_also_creates_zero_stock_balance(self):
        self.client.force_authenticate(self.manager)

        response = self.client.post(
            reverse("product-list"),
            {
                "sku": "SKU-NEW",
                "name": "New product",
                "unit_price": "4.20",
                "reorder_level": 3,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["available_stock"], 0)
        self.assertEqual(
            StockBalance.objects.get(product__sku="SKU-NEW").quantity,
            0,
        )

    def test_staff_can_read_active_products_but_not_create_or_see_inactive(self):
        self.make_product(sku="ACTIVE")
        self.make_product(sku="INACTIVE", is_active=False)
        self.client.force_authenticate(self.staff)

        list_response = self.client.get(reverse("product-list"))
        create_response = self.client.post(
            reverse("product-list"),
            {
                "sku": "SKU-STAFF",
                "name": "Staff product",
                "unit_price": "1.00",
                "reorder_level": 1,
            },
            format="json",
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual([item["sku"] for item in list_response.data], ["ACTIVE"])
        self.assertEqual(create_response.status_code, 403)

    def test_manager_cannot_delete_product_but_can_deactivate_it(self):
        product = self.make_product()
        self.client.force_authenticate(self.manager)

        delete_response = self.client.delete(reverse("product-detail", args=[product.id]))
        deactivate_response = self.client.patch(
            reverse("product-detail", args=[product.id]),
            {"is_active": False},
            format="json",
        )

        self.assertEqual(delete_response.status_code, 405)
        self.assertEqual(deactivate_response.status_code, 200)
        self.assertTrue(Product.objects.filter(pk=product.id).exists())
        self.assertFalse(Product.objects.get(pk=product.id).is_active)

    def test_staff_sees_only_active_stock_and_cannot_read_movements(self):
        active = self.make_product(sku="ACTIVE", quantity=5)
        self.make_product(sku="INACTIVE", is_active=False, quantity=7)
        self.client.force_authenticate(self.staff)

        stock_response = self.client.get(reverse("stock-list"))
        movements_response = self.client.get(reverse("stock-movements"))

        self.assertEqual(stock_response.status_code, 200)
        self.assertEqual([item["product_id"] for item in stock_response.data], [active.id])
        self.assertEqual(stock_response.data[0]["available_stock"], 5)
        self.assertEqual(movements_response.status_code, 403)

    def test_manager_and_staff_can_list_active_products_at_or_below_reorder_level(self):
        low_stock = self.make_product(sku="LOW", quantity=1)
        at_reorder_level = self.make_product(sku="THRESHOLD", quantity=2)
        self.make_product(sku="ABOVE", quantity=3)
        self.make_product(sku="INACTIVE", is_active=False, quantity=0)

        for user in (self.manager, self.staff):
            self.client.force_authenticate(user)
            response = self.client.get(reverse("stock-low-stock"))

            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.data,
                [
                    {
                        "product_id": low_stock.id,
                        "sku": "LOW",
                        "name": "Product LOW",
                        "available_stock": 1,
                        "reorder_level": 2,
                    },
                    {
                        "product_id": at_reorder_level.id,
                        "sku": "THRESHOLD",
                        "name": "Product THRESHOLD",
                        "available_stock": 2,
                        "reorder_level": 2,
                    },
                ],
            )

    def test_low_stock_list_requires_authentication(self):
        response = self.client.get(reverse("stock-low-stock"))

        self.assertEqual(response.status_code, 401)

    def test_manager_receipt_and_adjustment_update_balance_and_create_movements(self):
        product = self.make_product()
        self.client.force_authenticate(self.manager)

        receipt_response = self.client.post(
            reverse("stock-receipt"),
            {"product_id": product.id, "quantity": 8, "reason": "Supplier delivery"},
            format="json",
        )
        adjustment_response = self.client.post(
            reverse("stock-adjustment"),
            {"product_id": product.id, "quantity": -2, "reason": "Damaged items"},
            format="json",
        )

        self.assertEqual(receipt_response.status_code, 201)
        self.assertEqual(adjustment_response.status_code, 201)
        self.assertEqual(
            StockBalance.objects.get(product=product).quantity,
            6,
        )
        self.assertEqual(StockMovement.objects.filter(product=product).count(), 2)
        self.assertEqual(receipt_response.data["movement_type"], MovementType.RECEIPT)
        self.assertEqual(adjustment_response.data["created_by"], self.manager.username)

    def test_staff_cannot_change_stock(self):
        product = self.make_product()
        self.client.force_authenticate(self.staff)

        response = self.client.post(
            reverse("stock-receipt"),
            {"product_id": product.id, "quantity": 5, "reason": "Not permitted"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(StockBalance.objects.get(product=product).quantity, 0)

    def test_insufficient_adjustment_does_not_change_balance_or_write_movement(self):
        product = self.make_product(quantity=2)
        self.client.force_authenticate(self.manager)

        response = self.client.post(
            reverse("stock-adjustment"),
            {"product_id": product.id, "quantity": -3, "reason": "Correction"},
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(StockBalance.objects.get(product=product).quantity, 2)
        self.assertFalse(StockMovement.objects.filter(product=product).exists())

    def test_stock_movement_cannot_be_updated_or_deleted(self):
        product = self.make_product()
        movement = StockMovement.objects.create(
            product=product,
            movement_type=MovementType.RECEIPT,
            quantity_change=1,
            reason="Initial receipt",
            created_by=self.manager,
        )
        movement.reason = "Edited reason"

        with self.assertRaises(ValidationError):
            movement.save()
        with self.assertRaises(ValidationError):
            movement.delete()

        self.assertTrue(StockMovement.objects.filter(pk=movement.pk).exists())

    def test_receipt_must_be_positive_and_reason_is_required(self):
        product = self.make_product()
        self.client.force_authenticate(self.manager)

        zero_response = self.client.post(
            reverse("stock-receipt"),
            {"product_id": product.id, "quantity": 0, "reason": "No change"},
            format="json",
        )
        missing_reason_response = self.client.post(
            reverse("stock-receipt"),
            {"product_id": product.id, "quantity": 3, "reason": "  "},
            format="json",
        )

        self.assertEqual(zero_response.status_code, 400)
        self.assertEqual(missing_reason_response.status_code, 400)
        self.assertFalse(StockMovement.objects.filter(product=product).exists())


class ApiDocumentationTests(APITestCase):
    def test_openapi_schema_documents_api_and_bearer_authentication(self):
        response = self.client.get(reverse("schema"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["info"]["title"], "StockPilot API")
        self.assertIn("/api/v1/stock/low-stock/", response.data["paths"])
        self.assertIn(
            "/api/v1/insights/low-stock-summary/",
            response.data["paths"],
        )
        self.assertIn("jwtAuth", response.data["components"]["securitySchemes"])

    def test_swagger_and_redoc_pages_are_public(self):
        swagger_response = self.client.get(reverse("swagger-ui"))
        redoc_response = self.client.get(reverse("redoc"))

        self.assertEqual(swagger_response.status_code, 200)
        self.assertContains(swagger_response, 'id="swagger-ui"')
        self.assertEqual(redoc_response.status_code, 200)
        self.assertContains(redoc_response, "redoc")
