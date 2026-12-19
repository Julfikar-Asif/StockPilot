# StockPilot

StockPilot is a Django REST API for a small retailer to manage products, available stock, and orders. It prevents overselling and helps managers identify products that need replenishment.

## Overview

- **Problem:** Small retailers often track stock manually. Stock counts become outdated, orders may exceed available stock, and identifying products that need reordering takes time.
- **Users:** A **Manager** maintains the catalog and stock, reviews stock movements, and fulfills or cancels orders. **Staff** read the active catalog and availability and create and view their own orders.
- **Solution:** A secured API backed by PostgreSQL, with JWT authentication, auditable stock changes, order validation, and a manager-facing read-only LLM inventory summary.
- **10x claim:** Compare the time to find the complete low-stock list by scanning a CSV with the time to retrieve it from the JSON endpoint using the same 100-product synthetic catalog. Run five measurements, report actual results, and claim 10x only if the measured result reaches it.
- **Non-goals:** No frontend, payments, shipping integration, multiple warehouses, real customer data, scraping, webhooks in the MVP, scheduled jobs, or PDF/email reports.

## Five concepts

1. **API:** Product, stock, order, and insight endpoints. The LLM inventory summary is an API capability, not a separate concept.
2. **Database:** PostgreSQL persistence.
3. **Authentication:** JWT with Manager and Staff permissions.
4. **Deployment:** A live, testable API replaces PDF/email reporting.
5. **Containerized stack:** Docker Compose provides a repeatable local API + PostgreSQL environment and replaces scheduled background work.

The low-stock JSON endpoint remains part of the API. There is no scheduled report or PDF/email reporting in this scope. The LLM uses a zero-cost provider tier only, receives synthetic inventory data, and may be unavailable when its quota is exhausted.

## Domain rules

Read [GLOSSARY.md](./GLOSSARY.md) for canonical domain terms and [ADR 0001](./docs/adr/0001-single-available-stock-balance.md) for why the MVP uses one available-stock balance.

- A product has a unique SKU, name, BDT unit price, reorder level, and active flag.
- Available stock is the quantity that can be committed to new orders; it is not physical on-hand stock. It cannot be negative.
- Managers record positive receipts or signed, non-zero adjustments with a reason. Every change creates an immutable, user-attributed stock movement.
- Staff and managers can read active products and available stock. Only managers can mutate the catalog or stock and read the complete movement history.
- Low stock means available stock is less than or equal to the reorder level. Inactive products are excluded from staff ordering and low-stock results but remain available for historical review.
- Orders are all-or-nothing and commit available stock at placement. Order items snapshot product SKU, name, and BDT price.
- Only managers can fulfill or cancel placed orders. Fulfillment does not change stock; whole-order cancellation restores stock once. Staff see their own orders; managers see all orders.
- Duplicate product lines in an order request are rejected. Concurrent orders must not oversell stock; test this behavior against PostgreSQL.
- The manager-only LLM summary narrates verified low-stock facts without calculating or recommending. Return deterministic inventory facts alongside generated prose; fail explicitly if generation is unavailable.
- Demo data is synthetic: `seed_demo_data` creates 100 deterministic `SPDEMO-` products for the low-stock benchmark. Seed/reset stock changes use the audit service; `reset_demo_data --confirm` zeroes and deactivates only those products without deleting order or movement history. Demo credentials stay outside source control, and Django admin stays private.

## Architecture

```text
Client (Swagger UI, curl, or API client)
               |
               v
      Django REST Framework
  URLs -> JWT/permissions -> serializers
               |
               v
       Domain/service logic
     catalog, stock, orders, insight
               |
               v
           PostgreSQL
```

HTTP handling belongs in views and serializers; business rules such as stock changes and order placement belong in service functions. Use PostgreSQL transactions and row locks for concurrent stock updates and orders. Docker Compose is the local development stack; the no-cost demo deployment uses a Render web service with Neon managed PostgreSQL.

## Planned API

Use the `/api/v1/` prefix. Application endpoints require authentication except for obtaining or refreshing a JWT. OpenAPI documentation pages are public and read-only.

```text
GET    /api/schema/                              (public OpenAPI document)
GET    /api/docs/                                (public Swagger UI)
GET    /api/redoc/                               (public ReDoc)

POST   /api/v1/auth/token/
POST   /api/v1/auth/token/refresh/

GET    /api/v1/products/
POST   /api/v1/products/                         (manager)
GET    /api/v1/products/{id}/
PATCH  /api/v1/products/{id}/                    (manager)

GET    /api/v1/stock/
GET    /api/v1/stock/low-stock/                    (manager or staff)
POST   /api/v1/stock/receipts/                    (manager)
POST   /api/v1/stock/adjustments/                 (manager)
GET    /api/v1/stock/movements/                   (manager)
GET    /api/v1/insights/low-stock-summary/        (manager; LLM)

POST   /api/v1/orders/
GET    /api/v1/orders/
GET    /api/v1/orders/{id}/
POST   /api/v1/orders/{id}/cancel/                (manager)
POST   /api/v1/orders/{id}/fulfill/               (manager)
```

Return clear validation errors and use conflict responses for insufficient stock or invalid order-state transitions.

## Suggested structure

```text
manage.py
requirements.txt
.env.example
Dockerfile
docker-compose.yml
config/
apps/
  catalog/
  inventory/
  orders/
  insights/
docs/adr/
```

Generated files and credentials must not be committed. Keep secrets in environment variables; `.env.example` contains placeholders only.

## Tests and measurement

Prioritize these behaviors:

- A valid order reduces available stock and creates movement records.
- An order with insufficient stock leaves the database unchanged.
- Cancelling an order restores stock once, never twice.
- Staff cannot perform manager-only stock changes.
- Invalid quantities, duplicate lines, and unknown products return clear errors.
- The low-stock endpoint includes only active products at or below their reorder levels.
- Competing orders cannot make available stock negative.

Run database and locking tests against PostgreSQL, not SQLite. Benchmark the manual CSV scan and API against the same 100-product catalog from `seed_demo_data` for five runs and publish measured results only.

## Build and submission workflow

Build in milestones: establish a working API-to-PostgreSQL slice, add orders and their invariants, add the insight endpoint, then make the stack and hosted deployment straightforward to run and review. Keep documentation consistent with the settled domain rules. Include seeded synthetic demo data, a five-minute demo path, OpenAPI documentation, and the required `My 10x Solution - {Your Name and Surname}` overview document.

Add code comments only where they explain non-obvious business or concurrency reasoning; avoid narrating straightforward code.
