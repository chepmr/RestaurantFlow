# RestaurantFlow

RestaurantFlow is a web application for running a restaurant: guests browse the menu and book tables, customers order food and review dishes, and staff manage tables, reservations and the kitchen's order flow. It also offers a REST API and sends email notifications in the background.

It is my project for the SoftUni **Django Advanced** course (October 2026), built for the regular exam in December 2026.

> **Note:** During the exam evaluation the site ran live on AWS. That hosting has been shut down, so there is no public demo now. To try the project, follow [Running locally](#running-locally) or [Running with Docker Compose](#running-with-docker-compose).

## Demo accounts

Running `python manage.py create_demo_data` creates one account per role, plus sample tables, dishes, a reservation and an order. All demo accounts use the password **`Demo-Table-2026`**.

| Username | Role | What to try |
|---|---|---|
| `demo_manager` | Manager | Add and edit dishes and tables, manage all reservations and orders, delete reviews, manage allergens in `/admin/` |
| `demo_waiter` | Waiter | Kitchen board at `/orders/kitchen/`, move orders to the next status, book tables and take orders for guests |
| `demo_customer` | Customer | Book a table, place and cancel orders, review dishes, edit the profile |

You can also register a new customer account at `/accounts/register/`.

## Technologies

| Area | Tools |
|---|---|
| Backend | Python 3.14, Django 6.1, Django REST Framework 3.18 |
| Background tasks | Celery 5.7 with Redis 7 as the message broker, Celery beat for scheduled tasks |
| Database | PostgreSQL 17 (SQLite for quick local development) |
| Files and email | Amazon S3 via django-storages for uploads (optional; a local `media` folder otherwise), SMTP for email |
| Frontend | Django templates, Bootstrap 5, a little JavaScript |
| Serving | gunicorn, WhiteNoise for static files, Caddy for HTTPS |
| Tooling | Docker and Docker Compose, coverage.py, pyflakes |

## Features by role

### Guests (not signed in)
- Browse the menu, filter it by category and see each dish's allergens, average rating and reviews.
- See the restaurant's tables.
- Register or sign in.

### Customers
- **Reservations:** book one or more tables. The form is prefilled from the profile. Customers see, edit and cancel only their own reservations.
- **Orders:** choose a table and dishes with quantities; the total updates live while choosing. Customers see only their own orders and may cancel one only while it is still **Pending**.
- **Reviews:** rate a dish from 1 to 5 with an optional comment; one review per dish, which its author can edit or delete.
- **Profile:** edit name, phone number and avatar (JPG, PNG or WebP, up to 2 MB), or delete the account. Reservations and orders of a deleted account are kept without the customer link.
- **Emails:** a confirmation after booking a table, and a message when an order is ready.

### Waiters (`Waiters` group)
- See all tables, reservations and orders.
- Book tables and take orders for phone or walk-in guests; these are not linked to the waiter's own account.
- Change an order's status, and use the **kitchen board**: Pending, Preparing and Ready columns, oldest first, with one click to move an order on.

### Managers (`Managers` group)
- Everything a waiter can do, plus creating, editing and deleting dishes, tables, reservations and orders.
- Delete any review.
- Manage allergens in the Django admin.

### Administrators
- Full access through the Django admin at `/admin/`, with search and filters for every model.

The `Managers` and `Waiters` groups and their permissions are created automatically by `python manage.py migrate`.

## Business rules

- **Reservations** last 2 hours. A confirmed reservation cannot be in the past, its tables must have enough seats for all guests, and it cannot overlap another confirmed reservation of the same table (also across midnight). Back-to-back bookings are allowed.
- **Tables** that are out of service cannot be chosen for new reservations. A table cannot be deleted while it has orders or an active or upcoming reservation, and its capacity cannot drop below the guests of such a reservation.
- **Dishes** must have a name made of letters, numbers, spaces and hyphens and cost at least €0.50. A dish that appears in an order cannot be deleted, and unavailable dishes cannot be ordered.
- **Orders** move through Pending → Preparing → Ready → Served. Each order line stores the dish price at the time of ordering, so later menu changes do not alter existing orders. A second click on an outdated kitchen board does not skip a status.
- **Past reservations** that are still confirmed are marked **Completed** automatically every 15 minutes.

## Project structure

| App | Responsibility |
|---|---|
| `accounts` | Custom user model (`AppUser`), registration, login, profile, role groups and the owner/permission mixin |
| `menu` | Dishes and allergens |
| `reservations` | Tables, reservations and the reservation background tasks |
| `orders` | Orders, order lines, the kitchen board and the "order ready" email task |
| `reviews` | Dish reviews and ratings |
| `api` | REST API (serializers, viewsets, permissions) |
| `common` | Shared template tags and filters, background-task helper, the `create_demo_data` command |

Project settings, URLs, the Celery app and the home page live in `restaurant_op_system/`. Templates are in `templates/` (with shared partials for forms, pagination, status badges and messages, and custom 403, 404 and 500 pages) and static files in `static/`.

### Models

| Model | Main fields and relationships |
|---|---|
| `AppUser` | Django user with a unique email, phone number and avatar |
| `Allergen` | Unique name; many-to-many with `Dish` |
| `Dish` | Name, category, price, description, availability, allergens |
| `Table` | Unique number, capacity, location, in service |
| `Reservation` | Name, phone, date, time, guests, status; many-to-many with `Table`; optional customer (`AppUser`) |
| `Order` | Table, status, notes; optional customer; dishes through `OrderItem` |
| `OrderItem` | Order, dish, quantity, unit price (unique per order and dish) |
| `Review` | Author, dish, rating 1–5, comment (unique per author and dish) |

## Main pages

| Page | URL |
|---|---|
| Home | `/` |
| Menu | `/menu/dishes/` |
| Tables | `/reservations/tables/` |
| Reservations | `/reservations/list/` |
| Book a table | `/reservations/create/` |
| Orders | `/orders/` |
| Kitchen board | `/orders/kitchen/` |
| Register / sign in | `/accounts/register/`, `/accounts/login/` |
| Profile | `/accounts/profile/` |
| Admin | `/admin/` |

## REST API

The API lives under `/api/`. Opened in a browser, it shows Django REST Framework's browsable API (sign in at `/api/auth/login/`). Lists are paginated, 10 items per page.

| Method and URL | Who | Description |
|---|---|---|
| `GET /api/dishes/` | Anyone | Menu with allergens, average rating and review count; filter with `?category=starter` |
| `GET /api/dishes/<id>/` | Anyone | One dish |
| `POST`, `PUT`, `PATCH`, `DELETE /api/dishes/…` | Managers | Change the menu; a dish that appears in an order cannot be deleted (409) |
| `GET /api/orders/`, `GET /api/orders/<id>/` | Signed-in users | Customers get their own orders, staff get all; includes lines and total |
| `POST /api/orders/<id>/advance/` | Waiters, Managers | Move the order to its next status; send `{"status": "<status shown on your screen>"}`. An outdated status returns 409 |
| `POST /api/token/` | Anyone with an account | Exchange username and password for an API token |

Example with a token:

```bash
curl -X POST https://<host>/api/token/ -d "username=demo_waiter" -d "password=Demo-Table-2026"
curl -H "Authorization: Token <token>" https://<host>/api/orders/
```

## Background tasks

Celery workers handle work that should not slow down a page:

| Task | When |
|---|---|
| Reservation confirmation email | After a customer's reservation is saved |
| "Your order is ready" email | When a customer's order moves to Ready |
| Complete past reservations | Every 15 minutes (Celery beat) |

Tasks are queued only after the database transaction commits. If Redis cannot be reached, the error is logged and the page still works; only the email is lost.

## Running locally

Requires Python 3.14.

```bash
git clone https://github.com/chepmr/RestaurantFlow.git
cd RestaurantFlow
python -m venv .venv
```

Activate the virtual environment (`.\.venv\Scripts\Activate.ps1` on Windows, `source .venv/bin/activate` on macOS and Linux), then:

```bash
python -m pip install -r requirements-dev.txt
python manage.py migrate
python manage.py create_demo_data
python manage.py runserver
```

Open http://127.0.0.1:8000/. Without a `.env` file the project runs with `DEBUG=True`, SQLite and emails printed to the console. To use other settings, copy `.env.example` to `.env` and edit it.

### Background tasks locally

The site works without Redis, but emails and scheduled tasks need Redis and a worker. With Docker installed:

```bash
docker run -d --name restaurantflow-redis -p 6379:6379 redis:7-alpine
celery -A restaurant_op_system worker --loglevel info
celery -A restaurant_op_system beat --loglevel info
```

On Windows, start the worker with `--pool=solo`. Emails are printed in the worker's output.

## Running with Docker Compose

`docker-compose.yml` runs the whole stack: the web app (gunicorn), a one-off migration step, the Celery worker and beat, Redis and Caddy (HTTPS). PostgreSQL comes from `DATABASE_URL`, or from a local container with the `local-db` profile.

1. Copy `.env.example` to `.env` and set at least:
   ```
   DEBUG=False
   SECRET_KEY=<python -c "import secrets; print(secrets.token_urlsafe(50))">
   ALLOWED_HOSTS=localhost
   CSRF_TRUSTED_ORIGINS=https://localhost
   DATABASE_URL=postgres://restaurantflow:restaurantflow@db:5432/restaurantflow
   EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
   SITE_ADDRESS=localhost
   ```
2. Start everything and add the demo data:
   ```bash
   docker compose --profile local-db up -d --build
   docker compose exec web python manage.py create_demo_data
   ```
3. Open https://localhost/. Caddy uses its own certificate for `localhost`, so the browser shows a warning first.

`manage.py runserver` reads the same `.env` file, so remove or rename it before going back to running without Docker.

## Configuration

All settings come from environment variables or the `.env` file; `.env.example` describes each one.

| Variable | Purpose |
|---|---|
| `DEBUG` | `False` in production; enables HTTPS redirects and secure cookies |
| `SECRET_KEY` | Required when `DEBUG=False`; must not contain `$` (Docker Compose would treat it as a variable) |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Host names and origins the site is served from |
| `DATABASE_URL` | PostgreSQL connection string; SQLite when empty |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_REGION_NAME` | S3 bucket for uploads; the local `media` folder when empty |
| `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | Email delivery (SMTP in production) |
| `DEFAULT_FROM_EMAIL` | Sender of the notification emails |
| `REDIS_URL` | Celery broker (set automatically inside Docker Compose) |
| `SITE_ADDRESS` | Host name Caddy serves and gets an HTTPS certificate for |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS` | HTTPS settings used when `DEBUG=False` |

## Tests

```bash
python manage.py test
```

The test suite covers models, forms and their validation rules, views and permissions for every role, the REST API, the background tasks, template tags, error pages and the demo data command. To measure coverage:

```bash
python -m coverage run manage.py test
python -m coverage report
```

## Deployment

The project is not hosted at the moment. For the exam it ran as the Docker Compose stack on an Amazon EC2 server:

- **Amazon RDS** (PostgreSQL) held the database.
- **Amazon S3** stored uploaded avatars in a private bucket; pages used signed links that expire. The server's IAM role granted access, so no AWS keys were stored on it.
- **Caddy** served the site over HTTPS with a free Let's Encrypt certificate for the server's `sslip.io` host name.
- **SMTP** (Brevo) delivered the emails sent by the Celery worker.

The code still supports this setup: fill in the variables from [Configuration](#configuration) and follow the Docker Compose steps above to host it again.

## Author

**Atanas Naydenov**: SoftUni Django Advanced (October 2026) regular exam.
