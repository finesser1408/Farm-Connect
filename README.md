# FarmConnect

**FarmConnect** is a Zimbabwe-focused online agricultural marketplace connecting local farmers directly with customers, households, and local buyers. Farmers publish produce listings with transparent selling units, prices, available stock, and town/city location, while customers browse, manage a shopping cart, place orders, leave moderated reviews, submit enquiries, and opt in to marketplace updates.

Production site: [https://farmconnect.hpc.ac.zw](https://farmconnect.hpc.ac.zw)

---

## Table of Contents

- [Project Overview & Users](#project-overview--users)
- [Implemented Features](#implemented-features)
- [Current Status & Planned Work](#current-status--planned-work)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Local Development Setup](#local-development-setup)
- [Environment Configuration](#environment-configuration)
- [Database Migration Workflow](#database-migration-workflow)
- [Automated Testing & Build Commands](#automated-testing--build-commands)
- [API Overview](#api-overview)
- [Development & Contribution Workflow](#development--contribution-workflow)
- [License](#license)

---

## Project Overview & Users

Traditional agricultural supply chains often rely on multiple intermediaries, reducing visibility into produce origin and pricing. FarmConnect provides a structured digital marketplace for three primary user groups:

- **Visitors & Customers**: Browse the Homepage, Marketplace, About Us page, and product detail listings without signing in; build a guest cart; register/sign in to place orders, track order statuses, submit moderated product reviews and platform testimonials, contact FarmConnect, and subscribe to newsletter updates via double opt-in.
- **Farmers**: Register with farm details and public town/city/district location, undergo administrator approval, publish and edit produce listings with controlled selling units and decimal quantities, manage available stock, and accept or reject incoming order items.
- **Administrators (General Admin & Super Admin)**: Approve or suspend farmer accounts, moderate product listings (`active`, `hidden`, `removed`), moderate customer product reviews and platform testimonials, review orders and platform statistics, manage user accounts/roles (Super Admin), and inspect immutable `AdminAuditLog` records.

---

## Implemented Features

### Customer Marketplace & Ordering
- **Product Discovery**: Browse and filter across FarmConnect's seven approved agricultural categories (*Vegetables*, *Fruits*, *Grains and Cereals*, *Legumes and Pulses*, *Root and Tuber Crops*, *Oilseeds*, and *Livestock and Poultry*), search by keyword, sort by newest or price, and explore interactive category previews.
- **Controlled Selling Units & Decimal Quantities**: Listings support 12 controlled selling units (`kg`, `l`, `g`, `piece`, `head`, `bunch`, `bundle`, `tray`, `crate`, `bag`, `bucket`, `bird`), package descriptions where applicable, minimum order quantities, live stock validation, and `OrderItem` snapshot preservation.
- **Cart, Checkout & Order Tracking**: Guest and authenticated cart persistence, live cart price/unit reconciliation, checkout with atomic row-locked inventory deduction, pre-shipment cancellation with idempotent stock restoration, and customer order tracking.
- **Reviews & Testimonials**: Moderated product reviews (one per customer per product) and platform testimonials (one per customer, explicit public consent).

### Communications & User Support
- **Contact Us Workflow**: Public Contact Us form on `/about#contact` supporting guests, logged-out registered users, and authenticated users; persists `ContactEnquiry` rows in PostgreSQL before email dispatch, sends internal notifications (`Reply-To` customer) and customer acknowledgements, and enforces three-tier shared-NAT throttling (`30/hour` per real client IP, `5/hour` per account or normalized guest email).
- **Double Opt-In Newsletter Subscription**: Public newsletter signup on `/about#newsletter` with dedicated explicit-`POST` `/newsletter/confirm` and `/newsletter/unsubscribe` pages (`GET` never mutates state), URL token scrubbing, 24-hour single-use confirmation tokens stored strictly as domain-separated SHA-256 digests, uniform anti-enumeration `HTTP 200` responses, and `30/hour` IP + `3/hour` normalized-email throttling.
- **Password Reset**: Tokenized 24-hour password reset via email with rate limiting (`5/hour`) and configurable email transport (`smtp`, `resend`, or dev-only `django`).

### Farmer & Admin Portals
- **Farmer Dashboard**: Responsive dashboard for product listing creation/editing, stock management, order-item acceptance/rejection, analytics, and farm profile updates.
- **Admin Dashboard**: Role-based access control (`IsAdmin` / `IsSuperAdmin`), immutable `AdminAuditLog`, farmer approval workflow, product moderation, review/testimonial moderation, and read-only order oversight.

### Brand Identity, Theme & SEO
- **Application-Wide Light/Dark Theme**: Shared `next-themes` provider with persistent selection, system detection, `ThemeToggle` in Public, Farmer, and Admin navigation, and WCAG AA semantic tokens.
- **Brand Assets & Route-Aware Canonical SEO**: Official FarmConnect SVG/ICO/PNG/manifest/Open Graph brand assets and dynamic `RouteCanonical` metadata management for public routes.

---

## Current Status & Planned Work

### Important Implementation Notes
- **Simulated Payments Only**: Checkout payment options (EcoCash, OneMoney, Card/Transfer) are currently **simulated for testing** — no live payment gateway is integrated and no real funds are charged. Cash on Delivery remains `pending`, verified-purchase review badges remain disabled, and the Admin Dashboard explicitly reports verified sales totals as unavailable.
- **Delivery Policy**: Standard checkout currently reflects the deployed production order logic while delivery-fee confirmation work (`FC-01`) is tracked separately.

### Planned / Not Yet Implemented
- Live payment gateway integration and verified sales reconciliation.
- **Farm Buddy** AI/chatbot assistant (not yet implemented).
- Organisational data-retention / automated archival policy for `ContactEnquiry` and `NewsletterSubscriber`.
- Shared cache backend (e.g., `DatabaseCache` or Redis) if production Gunicorn is scaled beyond a single worker (`--workers 1`).
- Remaining dark-mode polish slices (`FC-031C3` `RegisterPage.tsx`, remaining `FC-031C4` About Us sections, and `FC-031D` dashboard charts/badges).

---

## Technology Stack

### Frontend (`frontend/`)
- **Framework & Build**: React 18, TypeScript 5.8, Vite 5
- **UI & Styling**: Tailwind CSS 3, shadcn/ui (Radix UI primitives), Lucide React, `next-themes`, Framer Motion
- **State & Networking**: TanStack React Query 5, Axios, React Router 6, React Hook Form + Zod
- **Testing**: Vitest 3, React Testing Library, jsdom (requires **Node.js 22+**)

### Backend (`backend/`)
- **Framework**: Django 6.1, Django REST Framework 3.18, Gunicorn 26
- **Authentication**: JWT via `djangorestframework-simplejwt` (with refresh-token blacklisting)
- **Utilities**: `django-cors-headers`, `django-filter`, Pillow (image verification)
- **Email Service**: Unified `EmailService` supporting organisational SMTP (`smtplib.SMTP` / `SMTP_SSL`), Resend API, and dev-only Django email backend with auto-escaped HTML and plain-text templates

### Database & Infrastructure
- **Database**: PostgreSQL 16 (`postgres:16-alpine`) in both isolated development and production
- **Containerisation & Proxy**: Docker Compose (`docker-compose.dev.yaml` for isolated development; `docker-compose.yaml` for production) with Nginx (`nginx:alpine`) reverse proxy

---

## Repository Structure

```text
Farm-Connect/
├── AGENTS.md                   # Engineering, safety, testing, and handover rules
├── README.md                   # Project documentation (this file)
├── docker-compose.dev.yaml     # Isolated development stack (project: farmconnect-dev)
├── docker-compose.yaml         # Production stack (project: farm-connect)
├── nginx-dev.conf              # Development gateway routing (/api/ -> dev-backend, / -> dev-frontend)
├── nginx-proxy.conf            # Production Nginx reverse proxy configuration
├── backend/
│   ├── backend/                # Django settings, root URLs, email_service.py, email templates, WSGI/ASGI
│   ├── users/                  # Custom User model, Farmer/Customer profiles, JWT auth, RBAC, AdminAuditLog
│   ├── products/               # Categories, Product listings, selling units, moderation
│   ├── orders/                 # Cart, Order, OrderItem snapshots, checkout, cancellation & stock restoration
│   ├── payments/               # Simulated Payment records
│   ├── reviews/                # PlatformTestimonial and ProductReview models & moderation APIs
│   ├── communications/         # ContactEnquiry & NewsletterSubscriber models, tokens, throttles, APIs, Admin
│   ├── .env.example            # Safe example environment configuration
│   ├── Dockerfile              # Backend container image
│   ├── manage.py               # Django CLI
│   └── requirements.txt        # Pinned Python dependencies
├── frontend/
│   ├── public/                 # Official FarmConnect favicons, manifest, og-image, robots.txt
│   ├── src/
│   │   ├── assets/             # Product and category imagery
│   │   ├── components/         # Navbar, Footer, RouteCanonical, ThemeToggle, ProductCard, ui/
│   │   ├── layouts/            # FarmerLayout, AdminLayout
│   │   ├── lib/                # api-client.ts, auth/cart/product contexts, services/, product-units.ts
│   │   ├── pages/              # Public, Customer, Farmer, Admin, About, Newsletter Confirm/Unsubscribe pages
│   │   ├── test/               # Vitest + React Testing Library test suites
│   │   ├── App.tsx             # Root router and providers
│   │   └── main.tsx            # React entry point
│   ├── Dockerfile              # Multi-stage Node 22 build + Nginx static image
│   ├── package.json            # Frontend dependencies and npm scripts
│   ├── tailwind.config.ts      # Theme tokens & Tailwind config
│   └── vite.config.ts          # Vite and Vitest configuration
└── docs/                       # Product, architecture, database, decision log, issue log & handover docs
```

---

## Local Development Setup

### Prerequisites
- **Docker & Docker Compose** (recommended — runs isolated PostgreSQL 16, Django/Gunicorn, Vite-built Nginx frontend, and dev gateway)
- **Node.js 22+** and **npm** (required for running frontend Vitest tests and Vite builds locally; Node 18 fails with `ERR_REQUIRE_ESM` on Vitest/jsdom)
- **Git**

### Isolated Docker Development Stack (`farmconnect-dev`)

Development is strictly isolated from production via `docker-compose.dev.yaml` (separate Compose project `farmconnect-dev`, separate database `farmconnect_dev`, separate volumes `farmconnect_dev_postgres_data` and `farmconnect_dev_media`, loopback-only ports `127.0.0.1:18080` and `127.0.0.1:18000`).

1. **Prepare local development environment file**:
   Create `backend/.env.development` (gitignored — never commit private env files) using safe local values based on `backend/.env.example`, including `DEV_POSTGRES_DB`, `DEV_POSTGRES_USER`, and `DEV_POSTGRES_PASSWORD`.

2. **Build and start the isolated development services**:
   ```bash
   docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml up -d --build
   ```

3. **Apply migrations to the development database**:
   ```bash
   docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py migrate
   ```

4. **Create a local admin superuser (optional)**:
   ```bash
   docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py createsuperuser
   ```

5. **Access the local development environment**:
   - Web application (via `dev-gateway`): `http://localhost:18080`
   - Backend API (direct): `http://localhost:18000/api/v1/`

### Optional Local Frontend Dev Server (HMR)

```bash
cd frontend
npm install
VITE_API_URL=http://localhost:18000/api/v1 npm run dev
```

*(Containerised builds use same-origin `/api/v1` routing through Nginx.)*

---

## Environment Configuration

See [`backend/.env.example`](backend/.env.example) for the canonical configuration template. Never commit `.env`, `backend/.env`, or `backend/.env.development`, and never log or store real secrets in repository files.

Example placeholder configuration:

```env
SECRET_KEY=replace-me-with-a-generated-secret-key
DEBUG=False
ALLOWED_HOSTS=farmconnect.hpc.ac.zw,127.0.0.1,localhost
FRONTEND_URL=https://farmconnect.hpc.ac.zw

# Primary email provider: "smtp", "resend", or "django" (DEBUG=True only)
PASSWORD_RESET_EMAIL_PROVIDER=smtp
EMAIL_HOST=mails.example.org
EMAIL_PORT=465
EMAIL_USE_TLS=False
EMAIL_USE_SSL=True
EMAIL_TIMEOUT=15
EMAIL_HOST_USER=your-official-email@example.org
EMAIL_HOST_PASSWORD=your-smtp-password
DEFAULT_FROM_EMAIL=farmconnect@hpc.ac.zw

# Optional dedicated Contact Us / Newsletter SMTP override (falls back to primary SMTP when omitted)
CONTACT_FORM_NOTIFICATION_EMAIL=farmconnect@hpc.ac.zw
CONTACT_FORM_EMAIL_TIMEOUT=8
NEWSLETTER_EMAIL_TIMEOUT=8

# Trusted reverse-proxy hop count for DRF rate limiting
# Production (CloudPanel -> farmconnect-nginx -> Gunicorn): 2
# Local dev-gateway: 1
DRF_NUM_PROXIES=2
```

Generate a fresh Django `SECRET_KEY` with:

```bash
python3 -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Note on reverse-proxy deployment: the Docker Nginx container does not terminate TLS directly; the upstream TLS proxy must forward HTTPS traffic to Nginx while preserving `Host`, `X-Forwarded-For`, and `X-Forwarded-Proto: https`.

---

## Database Migration Workflow

All schema changes must be generated and verified in the isolated `farmconnect-dev` environment first. Never run migrations against production (`farmconnect-db`) without explicit approval and a verified `pg_dump` backup.

```bash
# Check for pending model changes
docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py makemigrations --check --dry-run

# Inspect migration status
docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py showmigrations

# Inspect generated SQL before applying
docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py sqlmigrate <app_name> <migration_name>

# Apply migrations to isolated farmconnect_dev
docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py migrate
```

Never run `docker compose down -v` or remove persistent PostgreSQL/media volumes.

---

## Automated Testing & Build Commands

### Backend (Django — isolated `farmconnect-dev` test database)

```bash
# Django system checks & migration consistency
docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py check
docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py makemigrations --check --dry-run

# Run full backend test suite (or specific apps such as communications users)
docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py test
```

### Frontend (Node 22+ — TypeScript, Vitest & Vite Build)

```bash
cd frontend
npx tsc --noEmit
npx vitest run --maxWorkers=1
npm run build
```

---

## API Overview

Base prefix: `/api/v1/`

| Area | Endpoint | Method(s) | Access |
| :--- | :--- | :--- | :--- |
| **Auth** | `/api/v1/auth/register/`, `/login/`, `/token/refresh/` | `POST` | Public |
| **Auth** | `/api/v1/auth/profile/` | `GET`, `PUT`, `PATCH` | Authenticated |
| **Auth** | `/api/v1/auth/password-reset/`, `/password-reset/confirm/<uidb64>/<token>/` | `POST` | Public (throttled) |
| **Catalog** | `/api/v1/products/`, `/api/v1/products/<slug>/`, `/api/v1/products/categories/` | `GET`, `POST`, `PATCH`, `DELETE` | Public read / Farmer & Admin write |
| **Cart & Orders** | `/api/v1/cart/`, `/cart/add/`, `/cart/items/<id>/` | `GET`, `POST`, `PATCH`, `DELETE` | Customer |
| **Cart & Orders** | `/api/v1/cart/orders/`, `/orders/create/`, `/orders/<id>/` | `GET`, `POST`, `PATCH` | Customer |
| **Farmer Orders** | `/api/v1/cart/farmer/items/`, `/farmer/items/<id>/status/` | `GET`, `PATCH` | Approved Farmer |
| **Reviews** | `/api/v1/reviews/testimonials/`, `/reviews/products/<slug>/` | `GET`, `POST` | Public read / Customer write |
| **Communications** | `/api/v1/communications/contact/` | `POST` | Public (`OptionalJWTAuthentication`, throttled) |
| **Communications** | `/api/v1/communications/newsletter/subscribe/` | `POST` | Public (`OptionalJWTAuthentication`, throttled) |
| **Communications** | `/api/v1/communications/newsletter/confirm/`, `/newsletter/unsubscribe/` | `POST` (`GET` returns `405`) | Public (throttled) |
| **Admin** | `/api/v1/auth/admin/stats/`, `/admin/users/`, `/admin/farmers/`, `/admin/audit-logs/`, `/api/v1/reviews/admin/...` | `GET`, `POST`, `PATCH` | Admin / Super Admin |

---

## Development & Contribution Workflow

1. Read [`AGENTS.md`](AGENTS.md) and [`docs/README.md`](docs/README.md) before modifying code.
2. Develop and verify exclusively inside the isolated `farmconnect-dev` environment (`docker-compose.dev.yaml`); never modify production containers, production databases, or private `.env` files without explicit approval.
3. Keep changes narrowly scoped, run backend and frontend test suites plus `git diff --check` before requesting commit/push review, and never expose credentials, tokens, or secrets in code, logs, or documentation.
4. Update the relevant tracking and handover documents under `docs/06-progress/` (`PROGRESS_TRACKER.md`, `HANDOVER.md`) and `docs/05-project-memory/DECISION_LOG.md` at the end of each development session.

---

## License

This project is licensed under the MIT License.
