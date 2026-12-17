# System Architecture — FarmConnect

## 1. System Context & Target Users

FarmConnect is a full-stack agricultural marketplace serving three user groups:
- **Customers**: Browse fresh produce by category or search/location filters, estimate approximate town-to-town distances, manage carts, place orders, and track delivery status.
- **Farmers**: Register with farm details and public town/city location, publish/remove produce listings with images, accept/reject incoming order items, and update profile information.
- **Admins**: Moderate users, farmers, products, and orders via the `/admin` dashboard and Django Admin.

---

## 2. High-Level Architecture

```mermaid
flowchart LR
    User["Browser (Desktop & Mobile)"] -->|"HTTPS (farmconnect.hpc.ac.zw)"| CP["CloudPanel Reverse Proxy"]
    CP -->|"HTTP :8080"| Nginx["farmconnect-nginx (nginx:alpine)"]
    Nginx -->|"/"| FE["farmconnect-frontend (React 18 + Vite SPA)"]
    Nginx -->|"/api/*"| BE["farmconnect-backend (Django + DRF)"]
    Nginx -->|"/media/*"| FE
    BE -->|"PostgreSQL TCP :5432"| DB[("farmconnect-db (postgres:16-alpine)")]
    BE -->|"Media Volume"| Media[("media_data")]
    FE -->|"Read-Only Media Volume"| Media
    BE -->|"Password Reset / Mail (Prod)"| ProdMail["Org SMTP (STARTTLS/SSL) or Resend"]
    DevBE["farmconnect-dev-backend (DEBUG=True)"] -->|"Password Reset (Dev)"| Gmail["Gmail SMTP"]
```

---

## 3. Frontend Component Architecture

- **App Shell & Providers** ([frontend/src/App.tsx](../../frontend/src/App.tsx)):
  - `QueryClientProvider` (TanStack React Query) for server-state caching and invalidation.
  - `AuthProvider` ([auth-context.tsx](../../frontend/src/lib/auth-context.tsx)) for JWT session state and profile updates.
  - `CartProvider` ([cart-context.tsx](../../frontend/src/lib/cart-context.tsx)) for guest + authenticated cart synchronization.
  - `ProductProvider` ([product-context.tsx](../../frontend/src/lib/product-context.tsx)).
- **Layout Boundaries**:
  - Public/Customer pages render [`Navbar`](../../frontend/src/components/Navbar.tsx) and [`Footer`](../../frontend/src/components/Footer.tsx).
  - Farmer pages render inside [`FarmerLayout`](../../frontend/src/layouts/FarmerLayout.tsx) + [`DashboardSidebar`](../../frontend/src/components/DashboardSidebar.tsx) (`< 768px`: collapsible Radix `Sheet` drawer; `>= 768px`: persistent collapsible sidebar).
  - Admin pages render inside [`AdminLayout`](../../frontend/src/layouts/AdminLayout.tsx) + [`DashboardSidebar`](../../frontend/src/components/DashboardSidebar.tsx) (`< 768px`: collapsible drawer with mobile Logout and scroll-to-top; `AdminUsers`, `AdminFarmers`, and `AdminProducts` reuse shared components like [`AdminProductManagementPanel`](../../frontend/src/components/admin/AdminProductManagementPanel.tsx) & [`AdminProductFormDialog`](../../frontend/src/components/admin/AdminProductFormDialog.tsx) to adapt cleanly between `< 768px` stacked cards and `>= 768px` tables).
- **Interactive Category & Product Components**:
  - [`ShopByCategorySection`](../../frontend/src/components/ShopByCategorySection.tsx) + [`CategoryProductPreviewModal`](../../frontend/src/components/CategoryProductPreviewModal.tsx) + [`ProductCard`](../../frontend/src/components/ProductCard.tsx).
- **Public Navigation, Contact Anchor Routing & Brand Identity (`FC-033`, dev verified / pending release)**:
  - [`Navbar`](../../frontend/src/components/Navbar.tsx) renders `Home` (`/`), `Marketplace` (`/marketplace`, active on `/product/:id`), `Cart` (`/cart`), `About Us` (`/about`), and `Contact` (`/about#contact`) in desktop and mobile navigation, using one shared `useLayoutEffect`/`ResizeObserver`-measured hybrid Magic Line + left-to-right reveal indicator (`scaleX`, `transform-origin: left`) supporting mouse hover, keyboard focus, and `prefers-reduced-motion`.
  - [`About.tsx`](../../frontend/src/pages/About.tsx) preserves `section#contact` and `section#newsletter` with `scroll-margin-top: 80px` and a `useLocation()` `[location.hash, location.key]` effect so `/about#contact` and `/about#newsletter` scroll cleanly below the `64px` sticky navbar across `React.lazy` mounts, repeated same-page clicks, direct visits, and browser Back/Forward. The `#newsletter` section integrates directly with `POST /api/v1/communications/newsletter/subscribe/` via [`communications-service.ts`](../../frontend/src/lib/services/communications-service.ts), displaying the neutral API message without claiming definite email delivery.
  - Dedicated lazy-loaded routes `/newsletter/confirm` ([`NewsletterConfirmPage.tsx`](../../frontend/src/pages/NewsletterConfirmPage.tsx)) and `/newsletter/unsubscribe` ([`NewsletterUnsubscribePage.tsx`](../../frontend/src/pages/NewsletterUnsubscribePage.tsx)) capture the query token into React state, immediately scrub `?token=` from the visible browser URL (`setSearchParams(..., { replace: true })` / `history.replaceState`), never auto-submit on `GET`/page load (protecting against email scanner prefetching), and perform explicit `POST` confirmation/unsubscription with clear on-page status/error/retry states (and are excluded from `<link rel="canonical">` by [`RouteCanonical`](../../frontend/src/components/RouteCanonical.tsx)).
  - [`frontend/index.html`](../../frontend/index.html) and `frontend/public/` serve official `#28583D` / `#FBF9F5` Lucide `Leaf` brand assets (`favicon.svg`, multi-size `favicon.ico` `16/32/48`, `favicon-{16,32}x*.png`, `apple-touch-icon.png` `180×180`, `android-chrome-{192,512}x*.png`, `site.webmanifest`, `og-image.png` `1200×630`) and FarmConnect Open Graph / Twitter metadata (`https://farmconnect.hpc.ac.zw/og-image.png`) with zero customer-facing Lovable branding. Static `<link rel="canonical">` and `<meta property="og:url">` are intentionally omitted from `index.html` so SPA `try_files` fallback never marks sub-routes as duplicates of `/`; instead, [`RouteCanonical`](../../frontend/src/components/RouteCanonical.tsx) (mounted inside `<BrowserRouter>` in [`App.tsx`](../../frontend/src/App.tsx)) dynamically maintains fragment-free, query-free self-referencing canonical links for public indexable routes (`/`, `/marketplace`, `/about` including `/about#contact`, and `/product/:id`) and removes them on authenticated/transactional/unmatched routes.

---

## 4. Django Application & Service Boundaries

| App | Responsibility | Key Modules |
| :--- | :--- | :--- |
| `backend` | Settings, root URL routing, global exception handling, email service | `settings.py`, `urls.py`, `exceptions.py`, `email_service.py` |
| `users` | Custom `User` (`Super Admin` via `is_superuser` / `General Admin` via `user_type='admin'`), `FarmerProfile`, `CustomerProfile`, `AdminAuditLog`, JWT auth, password reset, rate limiting | `models.py`, `serializers.py`, `api_views.py`, `permissions.py`, `throttles.py` |
| `products` | `Category` (7 approved categories) and `Product` catalog, image validation, location/category filtering | `models.py`, `serializers.py`, `api_views.py`, `migrations/0004_seed_approved_categories.py` |
| `orders` | `Cart`, `CartItem`, `Order`, `OrderItem`, checkout, and farmer item fulfillment | `models.py`, `serializers.py`, `api_views.py`, `order_views.py` |
| `payments` | `Payment` model linked 1:1 with `Order` | `models.py`, `admin.py` |
| `reviews` | `PlatformTestimonial` and `ProductReview` models, anti-abuse validation, moderation workflow | `models.py`, `serializers.py`, `api_views.py`, `admin.py`, `urls.py` |
| `communications` | Public Contact Us enquiry persistence (`ContactEnquiry`, FC-032A/A6 live) and double opt-in Newsletter workflow (`NewsletterSubscriber`, `tokens.py`, `/newsletter/{subscribe,confirm,unsubscribe}/`, uniform neutral subscribe response, token-cycle-scoped delivery status persistence, throttles & confirmation templates — FC-032B2–B6 backend, frontend & manual dev UAT passed; pending release approval) | `models.py`, `tokens.py`, `serializers.py`, `api_views.py`, `authentication.py`, `throttles.py`, `admin.py`, `urls.py` |

---

## 5. Key Workflows & Data Flows

### Farmer Profile Update & Product Synchronization
1. Farmer submits updated `first_name`, `last_name`, `phone`, `farm_name`, `location`, and `description` on [`FarmerProfile`](../../frontend/src/pages/farmer/FarmerProfile.tsx).
2. Frontend sends `PATCH /api/v1/auth/profile/update/` via `updateProfile()`.
3. [`UserUpdateSerializer`](../../backend/users/serializers.py#L93-L128) validates and persists changes to `users_user` and `users_farmerprofile` in PostgreSQL.
4. Backend returns updated `UserSerializer` payload; `AuthContext` updates `user` state.
5. `FarmerProfile` invalidates `["products"]` and `["product"]` in React Query so **Featured Products**, **Marketplace**, **Shop by Category**, **Quick Preview**, and **Product Details** immediately fetch fresh `farmer_name` and `farmer_location` from PostgreSQL via [`ProductSerializer`](../../backend/products/serializers.py#L54-L95).

### REST API Authentication Flow
- `POST /api/v1/auth/login/` returns `access` (60 min) and `refresh` (1 day) JWTs stored in `localStorage` (`auth_tokens`).
- Axios request interceptor attaches `Authorization: Bearer <access>`.
- On `401`, Axios response interceptor calls `POST /api/v1/auth/token/refresh/` (`ActiveUserTokenRefreshView`) and retries the original request; on refresh failure, clears `auth_tokens` and redirects to `/login`.
- Suspending/deactivating a user (`is_active=False`) blacklists all existing `OutstandingToken` records via `revoke_user_refresh_tokens()`, and `ActiveUserTokenRefreshSerializer` rejects refresh exchanges (`401`) for inactive/missing users.

---

## 6. Environments, Docker & Reverse Proxy

- **Development (`docker-compose.dev.yaml`)**: Isolated network `farmconnect-dev-network`, gateway on `127.0.0.1:18080`, separate `farmconnect_dev_postgres_data` and `farmconnect_dev_media` volumes, `DEBUG=True`, Gmail SMTP enabled.
- **Production (`docker-compose.yaml`)**: Network `farmconnect`, Nginx proxy on `10.50.103.90:8080` behind CloudPanel reverse proxy for `farmconnect.hpc.ac.zw`, separate `postgres_data` and `media_data` volumes.
- **Media Sharing**: Both `backend`/`dev-backend` (read-write) and `frontend`/`dev-frontend` (read-only) mount the media volume so Nginx serves `/media/*` directly from the frontend container.

---

## 7. Security Controls & Trust Boundaries

- **Public vs. Authenticated**: Product browsing and category listing are `IsAuthenticatedOrReadOnly`; cart, checkout, and profile updates require valid JWTs.
- **Administrative RBAC & Audit Trail**: [`IsAdmin`](../../backend/users/permissions.py) allows active General Admins and Super Admins (`is_active=True`); [`IsSuperAdmin`](../../backend/users/permissions.py) restricts role assignments (`PATCH /api/v1/auth/admin/users/<pk>/role/`), administrator suspensions, user deletion, and audit log access (`GET /api/v1/auth/admin/audit-logs/`) to active Super Admins (`is_superuser=True`). Self-demotion, self-suspension, modifying Super Admins, and disabling the last active Super Admin are blocked; sensitive actions are recorded in immutable `AdminAuditLog` entries without secrets.
- **Ownership Enforcement**: `update_profile` scopes strictly to `request.user` and rejects privilege fields; `product_detail` (`PUT`/`PATCH`/`DELETE`) checks `product.farmer == request.user` (or admin); `update_order_item_status` filters by `product__farmer=request.user`.
- **Historical Data & Deletion Protection**: `Order.customer`, `OrderItem.product`, `Product.farmer`, `ProductReview.product`, and `ProductReview.customer` use `on_delete=PROTECT` to prevent ORM cascades. `NoHardDeleteAdminMixin` ([`backend/admin_mixins.py`](../../backend/backend/admin_mixins.py)) disables single and bulk hard deletion across `CustomUserAdmin`, `FarmerProfileAdmin`, `ProductAdmin`, `OrderAdmin`, `OrderItemAdmin`, `PaymentAdmin`, `PlatformTestimonialAdmin`, and `ProductReviewAdmin`; `DELETE /api/v1/auth/admin/users/<pk>/` rejects destructive user deletion (`400`, directing callers to `/status/` suspension); and `Product` `DELETE` performs soft removal (`moderation_status='removed'`). Only direct database superuser SQL or explicit shell deletion of child rows first remains a privileged backdoor.
- **Farmer & Product Moderation Enforcement**: [`users/permissions.py`](../../backend/users/permissions.py) (`is_approved_farmer_user`, `is_product_farmer_purchasable`, `is_product_publicly_visible`, `public_purchasable_product_q`) enforces both `FarmerProfile.status == 'approved'` (separate from `User.is_active`) and `Product.moderation_status == 'active'` across public catalog listings, direct product detail access, cart additions/updates, and checkout validation while preserving historical `OrderItem` and `ProductReview` rows via soft removal (`moderation_status='removed'`). All farmer and product moderation mutations log to `AdminAuditLog`.
- **Location Privacy**: Only public town/city/district strings (`FarmerProfile.location`) are exposed on products. Approximate distance calculation in [`zimbabwe-locations.ts`](../../frontend/src/lib/zimbabwe-locations.ts) runs client-side using static town centroids; no GPS or street addresses are collected or exposed.
- **Upload Validation**: Both `nginx-proxy.conf` and `nginx-dev.conf` allow `client_max_body_size 6M;` on `/api/` for multipart overhead, while `ProductImageField` strictly enforces `<= 5 MB`, `.jpg`/`.jpeg`/`.png`/`.webp`, and `Pillow` header verification.
- **Public Contact Enquiry Controls & Transport Isolation (FC-032A / FC-032A1 / FC-032A4A / FC-032A4D / FC-032A5 / FC-032A6 — Core Deployed in `897ef12`, UX & Three-Tier Throttling Pending Release)**: `POST /api/v1/communications/contact/` remains a public `AllowAny` endpoint using `OptionalJWTAuthentication` so guests, logged-out registered users, and authenticated users can all submit enquiries without requiring login (valid JWTs attach `user` via `SET_NULL`; guests, logged-out registered users, and expired/invalid JWTs persist with `user=None`). Rate limiting (`FC-032A6`) enforces three independent protections so visitors behind shared campus/institutional/carrier NATs (such as `192.168.50.1`, representing ~82% of observed traffic) do not block one another: (1) `ContactEnquiryIPRateThrottle` (`30/hour` per real client IP across both valid and invalid requests), (2) `ContactEnquiryAccountRateThrottle` (`5/hour` per authenticated `user.pk`, applied strictly after validation and immediately before enquiry creation), and (3) `ContactEnquiryGuestEmailRateThrottle` (`5/hour` per SHA-256 digest of validated, trimmed, lowercased guest email, applied strictly after validation and immediately before enquiry creation so invalid `400`s never consume enquiry quotas and raw emails are never used as cache keys). Strict field length and CR/LF/NUL header-injection validation, auto-escaped Django email templates, RFC 2047 UTF-8 SMTP subject encoding, `Reply-To` header support, dynamic timezone timestamp labels (`local_dt.tzname()`), bounded contact-specific email timeout (`CONTACT_FORM_EMAIL_TIMEOUT=8s` per email so two sequential sends stay well within Gunicorn's 30s default worker timeout while password resets keep `EMAIL_TIMEOUT=15s`), explicit timeout vs. SMTP failure classification, and PII-free error logging remain intact. Contact Us email transport supports dedicated `CONTACT_FORM_*` SMTP overrides (allowing development to send Contact Us emails through the organizational STARTTLS relay on port `587` using `ndube@hpc.ac.zw` as auth user & dev sender while password resets remain isolated on dev Gmail SMTP) with automatic fallback to standard organizational SMTP in production when `CONTACT_FORM_EMAIL_PROVIDER` is omitted (`farmconnect-backend` verified live at `mails.hpc.ac.zw:465` SSL, account/sender/recipient `farmconnect@hpc.ac.zw`, zero dev email leakage) and zero fallback to Gmail when dedicated settings are invalid. Enquiries are committed in PostgreSQL prior to email dispatch and delivery statuses are saved inside a `finally` block so mail failures never discard enquiries or leave handled failures stuck in `pending`; enquiry reference IDs remain preserved in PostgreSQL, Django Admin, backend responses, and internal/customer emails while the `About.tsx` frontend banner shows a simplified user-facing confirmation (or honest partial-success notice when `acknowledgement_email_sent` is `false`) without rendering an inline reference ID (`FC-032A5`). *(Live production deployment verified on `2026-12-15` at commit `897ef12`: `communications.0001_initial` applied to `farmconnect_db`, `farmconnect-backend` & `farmconnect-frontend` rebuilt/recreated, and production smoke test `ContactEnquiry` `#1` persisted with both emails accepted as `sent` in `5.28s` with clean backend logs.)*
- **Verified Production Proxy Chain & `DRF_NUM_PROXIES=2` Readiness (FC-032A1 / FC-032A6)**: `REST_FRAMEWORK['NUM_PROXIES']` is wired via `DRF_NUM_PROXIES` (validated non-negative), and `ContactEnquiryIPRateThrottle.get_ident()` strips empty `X-Forwarded-For` segments before selecting the trusted hop. Read-only 7-day log analysis (`1,027` requests in `farmconnect-nginx`, `FC-032A6`) verified the exact production two-hop chain: **CloudPanel (`192.168.50.119`, appends client/NAT IP) → `farmconnect-nginx` (appends `192.168.50.119`) → Gunicorn/Django**, proving `DRF_NUM_PROXIES=2` is the exact production setting (while single-proxy local `dev-gateway` uses `1`). `DRF_NUM_PROXIES=2` has been verified against both `ContactEnquiryIPRateThrottle` and `PasswordResetRateThrottle` in automated tests and awaits approved production rollout in `backend/.env`. **Cache Note**: Production currently uses Django's default `LocMemCache` with 1 Gunicorn sync worker; if `--workers > 1` is ever enabled, a shared cache backend (e.g. `DatabaseCache`) will be needed. **Open Policy Decision**: No data-retention or deletion-restriction policy has been defined for `ContactEnquiry`; this requires an explicit organisational decision.

---

## 8. Performance, Scalability & Monitoring Considerations

- **Current Optimizations**: `select_related('farmer', 'farmer__farmer_profile', 'category')` on product queries; `PageNumberPagination` (`page_size=10`, `max_page_size=100`); lazy-loaded React routes; React Query client caching.
- **Known Bottlenecks / Future Scaling** *(proposed, not load-tested)*:
  - Backend runs single-container Gunicorn/Django behind Nginx; horizontal scaling would require externalizing media storage (e.g., S3/object storage) instead of local Docker volumes.
  - Logging currently uses Python `logging` to container stdout/stderr (`backend/exceptions.py`, `email_service.py`); centralized log aggregation and uptime alerting are **Not yet verified / not configured**.
- **Load Claims**: No load testing has been performed; no specific concurrent-user capacity is claimed.

