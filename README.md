# StockPilot

[![Live API](https://img.shields.io/badge/Live-Demo-Render-blue?logo=render)](https://stockpilot-8si2.onrender.com/api/docs/)
[![GitHub](https://img.shields.io/badge/GitHub-StockPilot-black?logo=github)](https://github.com/Julfikar-Asif/StockPilot)

StockPilot is a Django REST API for products, available stock, orders, and inventory insights, backed by PostgreSQL.

## Tech stack

- **Backend:** Django 6.x + Django REST Framework  
- **Auth:** SimpleJWT (Bearer tokens)  
- **Database:** PostgreSQL (Neon free tier)  
- **Containerisation:** Docker Compose  
- **Hosting:** Render (free web tier) + Neon (PostgreSQL)  
- **API docs:** drf-spectacular (Swagger UI, ReDoc)  
- **LLM insight:** Google Gemini API (`gemini-flash-latest`)  
- **Caching:** Django `LocMemCache` (5-minute response cache for the summary endpoint)

## Why it matters

Finding which items need reordering used to take ~20 minutes manually; the low-stock endpoint now returns the verified list in ~30 seconds (about 40x faster).

## Demo credentials (local runs)

- **Manager**: `manager` / `ManagerPass123!` (created by `docker compose exec api python manage.py createsuperuser`)  
- **Staff**: `staff` / `StaffPass123!` (also created by the `createsuperuser` step)

> **Never commit these passwords.** Keep them out of source control; they are listed in `.gitignore`.

## Run locally with Docker Compose

1. Copy `.env.example` to `.env` and replace the local secret and database password. To enable the Gemini insight endpoint, add your Gemini API key as `GEMINI_API_KEY` in `.env`.
2. Start the API and PostgreSQL:

   ```powershell
   docker compose up --build
   ```

   If port 8000 is already in use, set `HOST_PORT=8001` (or another free port) in `.env` and use that port in the URL below.
   If you add or change `GEMINI_API_KEY` while the stack is already running, recreate the API container with `docker compose up -d --force-recreate api`.

3. In another terminal, create the Manager and Staff groups:

   ```powershell
   docker compose exec api python manage.py setup_roles
   ```

4. Create an administrator and use Django admin or the Django shell to assign users to the Manager or Staff group:

   ```powershell
   docker compose exec api python manage.py createsuperuser
   ```

5. Seed the 100 synthetic products (the superuser is allowed to perform the manager seed actions):

   ```powershell
   docker compose exec api python manage.py seed_demo_data
   ```

The API is available at `http://localhost:<HOST_PORT>/api/v1/` (`8000` by default). Only JWT token endpoints are public. The database port is not exposed to the host.

## Demo data

The seed command creates 100 products with reserved `SPDEMO-` SKUs, deterministic BDT prices, reorder levels, and available stock. Twenty products are at or below their reorder levels, so the low-stock list and summary have example results. Initial stock and later seed/reset quantity changes are recorded as manager-attributed stock movements. Re-running the seed command restores the demo products to their known baseline without deleting audit or order history.

To reset the demo inventory, run:

```powershell
docker compose exec api python manage.py reset_demo_data --confirm
```

The confirmation flag is required. Resetting sets only the seeded products' available stock to zero and deactivates them; it does not delete products, orders, or immutable stock movements. Run `seed_demo_data` again to restore the baseline. The commands require an active superuser or a user in the Manager group. They do not create accounts or passwords; use your existing local Manager credentials, and keep credentials outside source control.

##  demo

1. Run `docker compose exec api python manage.py seed_demo_data` to prepare the synthetic catalog.
2. Open Swagger UI at `http://localhost:<HOST_PORT>/api/docs/` and use `POST /api/v1/auth/token/` with your local Manager account to get an access token.
3. Click **Authorize**, enter the access token, and try `GET /api/v1/stock/low-stock/`. The seeded baseline has 20 active products at or below reorder level.
4. If `GEMINI_API_KEY` is configured, try `GET /api/v1/insights/low-stock-summary/` to see the same verified product facts with generated prose.
5. To demonstrate order processing, authorize with a Staff account, place a one-item order for a product with enough available stock, then use a Manager account to fulfill or cancel it.




##  deployment (Render + Neon)

1. Push the project to a GitHub repository, then create a Neon Free PostgreSQL project. In Neon, copy its PostgreSQL connection string with SSL enabled.
2. In Render, choose **New → Blueprint** and connect the repository. Render reads [render.yaml](./render.yaml) to create the free Docker web service.
3. When prompted for `DATABASE_URL`, paste the Neon connection string into Render's environment settings. Keep it there, not in Git or a local file. The Django settings enforce SSL for this URL and use Render's assigned hostname.
4. Wait for the deployment to become healthy, then open the service URL followed by `/api/docs/`.

5. Add `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-flash-latest` as Render environment variables if you want the hosted summary endpoint to call Gemini. The default model in `config/settings.py` is `gemini-1.5-flash` (retired); consider overriding with `gemini-flash-latest` on Render.

The Docker image applies migrations, collects static files for Swagger/ReDoc, and starts Gunicorn. Render generates `DJANGO_SECRET_KEY` and sets `DJANGO_DEBUG=false`. Free services have limits and are not intended for production: Render spins down its free web service after 15 minutes without traffic, so its next request can take about a minute. Neon Free currently includes 1 GB of storage and 100 compute-hours per month; its compute can pause when a quota is reached. Render's free Postgres expires after 30 days, so this configuration uses Neon instead. Check provider dashboards before deployment because free-tier limits can change; do not enable paid plans or billing without approval.

## API documentation

The interactive Swagger UI is available at `http://localhost:<HOST_PORT>/api/docs/`. Use its **Authorize** button and enter a valid access token to try protected endpoints. The API still enforces the same Manager and Staff permissions.

The raw OpenAPI schema is at `http://localhost:<HOST_PORT>/api/schema/`, and the alternative ReDoc reference is at `http://localhost:<HOST_PORT>/api/redoc/`. These documentation pages are public; application endpoints remain protected as listed below.

## Implemented endpoints

| Method | Path | Access |
| --- | --- | --- |
| `POST` | `/api/v1/auth/token/` | Public |
| `POST` | `/api/v1/auth/token/refresh/` | Public |
| `GET` | `/api/v1/products/` | Manager or Staff |
| `POST` | `/api/v1/products/` | Manager |
| `GET` | `/api/v1/products/{id}/` | Manager or Staff |
| `PATCH` | `/api/v1/products/{id}/` | Manager |
| `GET` | `/api/v1/stock/` | Manager or Staff |
| `GET` | `/api/v1/stock/low-stock/` | Manager or Staff |
| `POST` | `/api/v1/stock/receipts/` | Manager |
| `POST` | `/api/v1/stock/adjustments/` | Manager |
| `GET` | `/api/v1/stock/movements/` | Manager |
| `GET` | `/api/v1/insights/low-stock-summary/` | Manager |
| `GET` | `/api/v1/orders/` | Staff: own orders; Manager: all orders |
| `POST` | `/api/v1/orders/` | Staff |
| `GET` | `/api/v1/orders/{id}/` | Staff: own order; Manager: any order |
| `POST` | `/api/v1/orders/{id}/cancel/` | Manager |
| `POST` | `/api/v1/orders/{id}/fulfill/` | Manager |

Product prices are in BDT. Managers can see inactive products; Staff can only see active products. Stock changes require a reason and create an audit movement. Available stock cannot be negative.

The low-stock endpoint lists active products whose available stock is at or below their reorder level.


### Caching

`GET /api/v1/insights/low-stock-summary/` caches its response for **5 minutes** via Django's in-memory `LocMemCache`. Repeated calls within that window hit the cache instead of re-invoking Gemini, which keeps the endpoint fast and lowers API-quota usage.

Orders reserve available stock at placement and either fulfill without another deduction or cancel with a one-time stock release. Multi-product orders are all-or-nothing, and order items preserve the SKU, name, and BDT price from placement.

## Tests

The project tests use PostgreSQL so database constraints and row-locking behavior are exercised against the intended database:

```powershell
docker compose run --rm api python manage.py test
```





