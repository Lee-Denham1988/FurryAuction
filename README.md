# Paw & Gavel

A Django app for running a friendly, transparent silent auction at a furry convention. It currently supports published conventions, public lot browsing, timed bid placement, Django admin staff workflows, and a local SQLite database.

## Quick start

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Visit `http://127.0.0.1:8000/` for the public catalogue and `/console/` for the staff console. Staff users authenticate through `/admin/login/`; create a superuser with the command above, then use the console to create conventions, publish events, manage lots, review bids, and close lots. The original `/admin/` remains available for Django account and low-level data administration.

## Staff console

The console includes an overview dashboard, lot search and status filters, lot creation and editing, convention management, a private bid ledger, spreadsheet imports, a close-lot action that atomically records the highest bid that meets the reserve, and a public live display board. Bidder identities remain hidden on public pages and visible only to staff.

Bidder accounts can be created from the public lot detail page. The display board is available at `/display/<convention-slug>/` and is designed for a projector or large screen; it refreshes active lot amounts and bid counts every five seconds without exposing bidder identities.

### Importing lots

Open **Lots > Import spreadsheet**, select a convention, and upload a CSV or Excel `.xlsx` file. The first row must contain `title`, `description`, `starting_price`, `opens_at`, and `closes_at`. Optional columns are `seller_name`, `category`, `image_url`, `bid_increment`, `reserve_price`, and `status`. Use ISO-style dates such as `2026-08-08 18:00`. Lot numbers are assigned automatically, and an invalid row cancels the entire import so partial catalogues are not created.

## Auction rules

- Lots accept bids only while their status is `Open for bids` and the current UTC time is between `opens_at` and `closes_at`.
- Lot numbers are assigned automatically in sequence within each convention when staff create a lot; they are not entered manually.
- Each new bid must be at least the current bid plus the configured increment.
- Bid creation locks the lot row inside a database transaction to avoid stale minimum-bid checks during concurrent requests.
- Bidder names are not shown publicly. The admin provides staff-only bid history.

## Configuration

Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, and `DJANGO_TIME_ZONE` through the environment for deployment. SQLite is intended for local development; use PostgreSQL with a production deployment and configure static files, HTTPS, backups, email, and error monitoring.

Payment processing is deliberately not included yet. Add a provider boundary with signed, idempotent webhooks before accepting real payments, and do not store card data in this application.
