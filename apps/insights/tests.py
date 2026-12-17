from unittest.mock import Mock, patch

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.urls import reverse
import httpx
from google.genai import errors
from rest_framework.test import APITestCase

from apps.catalog.models import Product
from apps.insights.services import (
    SummaryGenerationUnavailable,
    generate_low_stock_summary,
)
from apps.inventory.models import StockBalance
from apps.roles import MANAGER_GROUP, STAFF_GROUP


class LowStockSummaryApiTests(APITestCase):
    def setUp(self):
        manager_group, _ = Group.objects.get_or_create(name=MANAGER_GROUP)
        staff_group, _ = Group.objects.get_or_create(name=STAFF_GROUP)
        self.manager = User.objects.create_user(
            username="insight-manager",
            password="test-pass-123",
        )
        self.manager.groups.add(manager_group)
        self.staff = User.objects.create_user(
            username="insight-staff",
            password="test-pass-123",
        )
        self.staff.groups.add(staff_group)

    def make_product(self, *, sku, quantity, is_active=True):
        product = Product.objects.create(
            sku=sku,
            name=f"Product {sku}",
            unit_price="12.50",
            reorder_level=2,
            is_active=is_active,
        )
        StockBalance.objects.create(product=product, quantity=quantity)
        return product

    @patch(
        "apps.insights.views.generate_low_stock_summary",
        return_value="Two products need attention.",
    )
    def test_manager_gets_database_facts_separately_from_generated_summary(self, generate_summary):
        low_product = self.make_product(sku="LOW", quantity=1)
        threshold_product = self.make_product(sku="THRESHOLD", quantity=2)
        self.make_product(sku="ABOVE", quantity=3)
        self.make_product(sku="INACTIVE", quantity=0, is_active=False)
        self.client.force_authenticate(self.manager)

        response = self.client.get(reverse("low-stock-summary"))

        expected_products = [
            {
                "product_id": low_product.id,
                "sku": "LOW",
                "name": "Product LOW",
                "available_stock": 1,
                "reorder_level": 2,
            },
            {
                "product_id": threshold_product.id,
                "sku": "THRESHOLD",
                "name": "Product THRESHOLD",
                "available_stock": 2,
                "reorder_level": 2,
            },
        ]
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            {
                "low_stock_count": 2,
                "products": expected_products,
                "summary": "Two products need attention.",
            },
        )
        generate_summary.assert_called_once_with(expected_products)

    def test_staff_cannot_access_low_stock_summary(self):
        self.client.force_authenticate(self.staff)

        response = self.client.get(reverse("low-stock-summary"))

        self.assertEqual(response.status_code, 403)

    def test_low_stock_summary_requires_authentication(self):
        response = self.client.get(reverse("low-stock-summary"))

        self.assertEqual(response.status_code, 401)

    @override_settings(GEMINI_API_KEY="")
    def test_missing_gemini_key_returns_service_unavailable(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(reverse("low-stock-summary"))

        self.assertEqual(response.status_code, 503)
        self.assertIn("GEMINI_API_KEY", response.data["detail"])

    @patch(
        "apps.insights.views.generate_low_stock_summary",
        side_effect=SummaryGenerationUnavailable("Gemini is unavailable."),
    )
    def test_provider_failure_returns_service_unavailable(self, generate_summary):
        self.client.force_authenticate(self.manager)

        response = self.client.get(reverse("low-stock-summary"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["detail"], "Gemini is unavailable.")


class GeminiSummaryServiceTests(TestCase):
    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-test")
    @patch("apps.insights.services.genai.Client")
    def test_summary_uses_gemini_and_returns_trimmed_text(self, gemini_client):
        client = gemini_client.return_value.__enter__.return_value
        client.models.generate_content.return_value = Mock(text="  Summary text.  ")

        summary = generate_low_stock_summary([{"sku": "SYN-1"}])

        self.assertEqual(summary, "Summary text.")
        gemini_client.assert_called_once()
        client.models.generate_content.assert_called_once()

    @override_settings(GEMINI_API_KEY="test-key")
    @patch("apps.insights.services.genai.Client")
    def test_api_quota_error_is_reported_as_unavailable(self, gemini_client):
        client = gemini_client.return_value.__enter__.return_value
        client.models.generate_content.side_effect = errors.APIError(
            429,
            {"error": {"message": "quota exhausted"}},
        )

        with self.assertRaises(SummaryGenerationUnavailable):
            generate_low_stock_summary([])

    @override_settings(GEMINI_API_KEY="test-key")
    @patch("apps.insights.services.genai.Client")
    def test_network_error_is_reported_as_unavailable(self, gemini_client):
        client = gemini_client.return_value.__enter__.return_value
        client.models.generate_content.side_effect = httpx.ConnectError(
            "connection failed"
        )

        with self.assertRaises(SummaryGenerationUnavailable):
            generate_low_stock_summary([])

