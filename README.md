# The Blooming Chapter — Backend (API)

Django 5 + Django REST Framework, PostgreSQL, Redis and Celery.
This is the API for the bookshop, café and flower shop. The website and admin CRM
are a **separate project**: `thebloomingchapter_frontend`.

```
thebloomingchapter_backend/
├── config/               settings, urls, celery, wsgi
├── apps/                 accounts · books · cafe · flowers · orders · payments
│                         notifications · chat · dashboard · core
├── nginx/default.conf    serves /api, /static, /media on port 8000
├── docker-compose.yml    db · redis · backend · worker · nginx
├── Dockerfile · entrypoint.sh · requirements.txt
└── .env.example
```

## Run with Docker

```bash
cp .env.example .env        # edit secrets: DB password, SECRET_KEY, email, gateways
docker compose up -d --build
```

- API: http://localhost:8000/api/
- Swagger docs: http://localhost:8000/api/docs/
- Django admin: http://localhost:8000/django-admin/

With `SEED_DEMO_DATA=1` you get sample books (with PDFs), menu and flowers, plus:

| Role | Login |
|---|---|
| Admin | `admin@thebloomingchapter.local` / `Admin@12345` |
| Customer | `reader@thebloomingchapter.local` / `Reader@12345` |

**Change these passwords before going live**, and set `SEED_DEMO_DATA=0`.

```bash
docker compose logs -f backend worker          # emails print here when EMAIL_BACKEND=console
docker compose exec backend python manage.py createsuperuser
docker compose exec backend python manage.py test apps.core
```

## Run without Docker (development)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate && python manage.py seed_demo
python manage.py runserver 8000
```

Without any environment variables it uses SQLite, prints emails to the console,
runs Celery tasks inline and allows the frontend at `http://localhost:3000`.
Set `DATABASE_URL=postgres://...` to use PostgreSQL.

## Connecting to the frontend

The two projects talk over HTTP only:

| Here (backend `.env`) | There (frontend `.env`) |
|---|---|
| `CORS_ALLOWED_ORIGINS` = frontend origin, e.g. `http://localhost:3000` | `NEXT_PUBLIC_API_URL` = this API, e.g. `http://localhost:8000/api` |
| `FRONTEND_URL` = frontend address (email links, payment redirects) | |
| `GOOGLE_CLIENT_ID` | `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (same value) |

In production you'd typically use two subdomains, e.g. `api.thebloomingchapter.com`
(this project) and `thebloomingchapter.com` (frontend), each behind HTTPS.

## Payments and other services

**Email (Gmail):** turn on 2-step verification, create an *App password*, then set
`EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD`.

**Google login:** Google Cloud Console → Credentials → *OAuth client ID (Web)*. Add the
frontend's address to *Authorised JavaScript origins*. Put the ID in `GOOGLE_CLIENT_ID`.

**SSLCommerz:** sandbox store at developer.sslcommerz.com. Set `SSLCOMMERZ_STORE_ID`,
`SSLCOMMERZ_STORE_PASSWORD`. Callbacks: `{BACKEND_URL}/api/payments/sslcommerz/success|fail|cancel|ipn/`

**bKash:** Tokenized Checkout sandbox credentials from developer.bka.sh. Set the four
`BKASH_*` values. Callback: `{BACKEND_URL}/api/payments/bkash/callback/`.

> Gateways must reach `BACKEND_URL`. For local testing, expose port 8000 with a tunnel
> (ngrok/cloudflared) and set `BACKEND_URL` to that https address.

**Going live:** `*_SANDBOX=False`, HTTPS in front of nginx, `DJANGO_DEBUG=False`,
`SECURE_COOKIES=True`, your domains in `DJANGO_ALLOWED_HOSTS`,
`DJANGO_CSRF_TRUSTED_ORIGINS` and `CORS_ALLOWED_ORIGINS`, and back up the
`pgdata`, `media` and `private_media` volumes.

## Key design points

| Concern | How it's handled |
|---|---|
| PDF protection | PDFs live in a **private volume** nginx never serves. `/api/books/<slug>/read/` streams the full file only to owners or for free books; others get a server-cut preview. `/download/` is 403 unless bought. |
| Payments | Order is created `pending`, the gateway calls back, the backend **validates server-to-server** and checks the amount, then `mark_order_paid()` runs (idempotent, row lock). |
| After payment | Stock reduced, PDF access granted, in-app notification + email receipt, staff notified. |
| Auth | JWT (SimpleJWT) with refresh rotation and blacklist on logout; signed email verification; Google ID-token verification. |
| CRM security | Every `/api/admin/*` view requires `IsStaff`; `/api/auth/admin/login/` rejects non-staff. |

## API overview

| Area | Endpoints |
|---|---|
| Auth | `auth/register/` · `verify-email/` · `resend-verification/` · `login/` · `admin/login/` · `google/` · `token/refresh/` · `logout/` · `me/` · `password/change/` · `password/reset/` · `password/reset/confirm/` |
| Books | `books/` · `books/<slug>/` · `read/` · `download/` · `progress/` · `books/library/` · `my-purchases/` · `continue-reading/` · `categories/` |
| Café / flowers | `cafe/items/` · `cafe/categories/` · `flowers/` · `flowers/<slug>/` |
| Cart & orders | `cart/` · `cart/items/` · `orders/checkout/` · `orders/` · `orders/<no>/` · `orders/<no>/cancel/` |
| Payments | `payments/bkash/init/` · `payments/sslcommerz/init/` · callbacks · `payments/` |
| Notifications / chat | `notifications/` · `unread-count/` · `mark-all-read/` · `chat/messages/` |
| CRM (`admin/…`, staff) | `dashboard/` · `orders/` · `payments/` · `books/` · `authors/` · `menu-items/` · `flowers/` · `users/` · `conversations/` · `notifications/broadcast/` |

## Where to change things

- Delivery fee: `DELIVERY_FEE` in `.env`
- Email wording: `apps/accounts/emails.py`, `apps/orders/services.py`
- Order status messages: `STATUS_MESSAGES` in `apps/orders/services.py`
- Shop name: `SITE_NAME`
