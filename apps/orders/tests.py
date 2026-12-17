from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth.models import Group, User
from django.urls import reverse
from django.db import close_old_connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient, APITestCase

from apps.inventory.models import StockBalance
from apps.roles import MANAGER_GROUP, STAFF_GROUP


class OrderPlacementApiTests(APITestCase):
    def setUp(self):
        manager_group, _ = Group.objects.get_or_create(name=MANAGER_GROUP)
        staff_group, _ = Group.objects.get_or_create(name=STAFF_GROUP)
        self.manager = User.objects.create_user(username="order-manager", password="test-pass-123")
        self.manager.groups.add(manager_group)
        self.staff = User.objects.create_user(username="order-staff", password="test-pass-123")
        self.staff.groups.add(staff_group)
        self.client.force_authenticate(self.manager)

        product_response = self.client.post(
            reverse("product-list"),
            {
                "sku": "ORDER-1",
                "name": "Order product",
                "unit_price": "12.50",
                "reorder_level": 2,
            },
            format="json",
        )
        self.assertEqual(product_response.status_code, 201)
        self.product = product_response.data

        receipt_response = self.client.post(
            reverse("stock-receipt"),
            {
                "product_id": self.product["id"],
                "quantity": 8,
                "reason": "Initial receipt",
            },
            format="json",
        )
        self.assertEqual(receipt_response.status_code, 201)
        self.client.force_authenticate(self.staff)

    def test_staff_order_reserves_stock_and_returns_placement_snapshots(self):
        response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 3}]},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "placed")
        self.assertEqual(
            response.data["items"],
            [
                {
                    "product_id": self.product["id"],
                    "sku": "ORDER-1",
                    "name": "Order product",
                    "quantity": 3,
                    "unit_price": "12.50",
                }
            ],
        )

        stock_response = self.client.get(reverse("stock-list"))
        self.assertEqual(stock_response.data[0]["available_stock"], 5)

    def test_order_item_snapshot_survives_later_catalog_changes(self):
        order_response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 2}]},
            format="json",
        )
        self.assertEqual(order_response.status_code, 201)
        self.client.force_authenticate(self.manager)
        update_response = self.client.patch(
            reverse("product-detail", args=[self.product["id"]]),
            {"sku": "ORDER-1-UPDATED", "name": "Renamed", "unit_price": "99.00"},
            format="json",
        )
        self.assertEqual(update_response.status_code, 200)
        self.client.force_authenticate(self.staff)

        order_detail = self.client.get(
            reverse("order-detail", args=[order_response.data["id"]])
        )

        self.assertEqual(order_detail.data["items"][0]["sku"], "ORDER-1")
        self.assertEqual(order_detail.data["items"][0]["name"], "Order product")
        self.assertEqual(order_detail.data["items"][0]["unit_price"], "12.50")

    def test_manager_cannot_place_an_order(self):
        self.client.force_authenticate(self.manager)

        response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 3}]},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(reverse("stock-list")).data[0]["available_stock"], 8)
        self.assertEqual(self.client.get(reverse("order-list")).data, [])

    def test_insufficient_item_rejects_entire_order_without_stock_or_order_changes(self):
        self.client.force_authenticate(self.manager)
        other_product_response = self.client.post(
            reverse("product-list"),
            {
                "sku": "ORDER-2",
                "name": "Second order product",
                "unit_price": "4.00",
                "reorder_level": 1,
            },
            format="json",
        )
        other_product_id = other_product_response.data["id"]
        self.client.post(
            reverse("stock-receipt"),
            {
                "product_id": other_product_id,
                "quantity": 1,
                "reason": "Initial receipt",
            },
            format="json",
        )
        self.client.force_authenticate(self.staff)

        response = self.client.post(
            reverse("order-list"),
            {
                "items": [
                    {"product_id": self.product["id"], "quantity": 4},
                    {"product_id": other_product_id, "quantity": 2},
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        stock_response = self.client.get(reverse("stock-list"))
        available_by_product = {
            entry["product_id"]: entry["available_stock"]
            for entry in stock_response.data
        }
        self.assertEqual(available_by_product[self.product["id"]], 8)
        self.assertEqual(available_by_product[other_product_id], 1)
        self.assertEqual(self.client.get(reverse("order-list")).data, [])

    def test_duplicate_product_lines_are_rejected_without_changing_stock(self):
        response = self.client.post(
            reverse("order-list"),
            {
                "items": [
                    {"product_id": self.product["id"], "quantity": 1},
                    {"product_id": self.product["id"], "quantity": 2},
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        stock_response = self.client.get(reverse("stock-list"))
        self.assertEqual(stock_response.data[0]["available_stock"], 8)
        self.assertEqual(self.client.get(reverse("order-list")).data, [])

    def test_inactive_and_unknown_products_cannot_be_ordered(self):
        self.client.force_authenticate(self.manager)
        self.client.patch(
            reverse("product-detail", args=[self.product["id"]]),
            {"is_active": False},
            format="json",
        )
        self.client.force_authenticate(self.staff)

        inactive_response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 1}]},
            format="json",
        )
        unknown_response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": 999999, "quantity": 1}]},
            format="json",
        )

        self.assertEqual(inactive_response.status_code, 400)
        self.assertEqual(unknown_response.status_code, 400)
        self.assertEqual(
            self.client.get(reverse("stock-list")).data,
            [],
        )
        self.assertEqual(self.client.get(reverse("order-list")).data, [])

    def test_manager_cancellation_restores_stock_once(self):
        order_response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 3}]},
            format="json",
        )
        order_id = order_response.data["id"]
        self.client.force_authenticate(self.manager)

        cancel_url = reverse("order-cancel", args=[order_id])
        first_response = self.client.post(cancel_url)
        second_response = self.client.post(cancel_url)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(first_response.data["status"], "cancelled")
        self.assertEqual(second_response.status_code, 409)
        self.assertEqual(
            StockBalance.objects.get(product_id=self.product["id"]).quantity,
            8,
        )
        movements = self.client.get(reverse("stock-movements")).data
        movement_types = {entry["movement_type"] for entry in movements}
        self.assertEqual(movement_types, {"receipt", "reservation", "release"})
        self.assertEqual(
            sum(entry["movement_type"] == "release" for entry in movements),
            1,
        )

    def test_staff_cannot_fulfill_or_cancel_orders(self):
        order_response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 3}]},
            format="json",
        )
        order_id = order_response.data["id"]

        cancel_response = self.client.post(reverse("order-cancel", args=[order_id]))
        fulfill_response = self.client.post(reverse("order-fulfill", args=[order_id]))

        self.assertEqual(cancel_response.status_code, 403)
        self.assertEqual(fulfill_response.status_code, 403)
        self.assertEqual(
            StockBalance.objects.get(product_id=self.product["id"]).quantity,
            5,
        )

    def test_manager_fulfillment_changes_status_without_deducting_stock_again(self):
        order_response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 3}]},
            format="json",
        )
        order_id = order_response.data["id"]
        self.client.force_authenticate(self.manager)

        fulfill_response = self.client.post(reverse("order-fulfill", args=[order_id]))
        cancel_response = self.client.post(reverse("order-cancel", args=[order_id]))

        self.assertEqual(fulfill_response.status_code, 200)
        self.assertEqual(fulfill_response.data["status"], "fulfilled")
        self.assertEqual(cancel_response.status_code, 409)
        self.assertEqual(
            StockBalance.objects.get(product_id=self.product["id"]).quantity,
            5,
        )

    def test_staff_can_only_read_their_own_orders(self):
        self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 1}]},
            format="json",
        )
        other_staff_group = Group.objects.get(name=STAFF_GROUP)
        other_staff = User.objects.create_user(username="other-staff", password="test-pass-123")
        other_staff.groups.add(other_staff_group)
        self.client.force_authenticate(other_staff)
        other_response = self.client.post(
            reverse("order-list"),
            {"items": [{"product_id": self.product["id"], "quantity": 1}]},
            format="json",
        )
        self.assertEqual(other_response.status_code, 201)

        self.client.force_authenticate(self.staff)
        staff_orders = self.client.get(reverse("order-list"))
        self.client.force_authenticate(self.manager)
        manager_orders = self.client.get(reverse("order-list"))

        self.assertEqual(len(staff_orders.data), 1)
        self.assertEqual(len(manager_orders.data), 2)


class ConcurrentOrderPlacementApiTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        manager_group, _ = Group.objects.get_or_create(name=MANAGER_GROUP)
        staff_group, _ = Group.objects.get_or_create(name=STAFF_GROUP)
        manager = User.objects.create_user(username="concurrency-manager", password="test-pass-123")
        manager.groups.add(manager_group)
        self.staff = User.objects.create_user(
            username="concurrency-staff",
            password="test-pass-123",
        )
        self.staff.groups.add(staff_group)

        manager_client = APIClient()
        manager_client.force_authenticate(manager)
        product_response = manager_client.post(
            reverse("product-list"),
            {
                "sku": "LAST-UNIT",
                "name": "Last unit",
                "unit_price": "1.00",
                "reorder_level": 0,
            },
            format="json",
        )
        self.product_id = product_response.data["id"]
        manager_client.post(
            reverse("stock-receipt"),
            {
                "product_id": self.product_id,
                "quantity": 1,
                "reason": "Initial stock",
            },
            format="json",
        )

    def test_only_one_simultaneous_order_can_claim_the_last_unit(self):
        barrier = Barrier(2)

        def place_order():
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(self.staff)
                barrier.wait(timeout=10)
                response = client.post(
                    reverse("order-list"),
                    {"items": [{"product_id": self.product_id, "quantity": 1}]},
                    format="json",
                )
                return response.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: place_order(), range(2)))

        self.assertCountEqual(results, [201, 409])
        manager_client = APIClient()
        manager_client.force_authenticate(
            User.objects.get(username="concurrency-manager")
        )
        stock = manager_client.get(reverse("stock-list"))
        orders = manager_client.get(reverse("order-list"))

        self.assertEqual(stock.data[0]["available_stock"], 0)
        self.assertEqual(len(orders.data), 1)
