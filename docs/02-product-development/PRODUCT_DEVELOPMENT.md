# Product Development — FarmConnect

## 1. Technology Stack (Verified)

### Frontend ([frontend/package.json](../../frontend/package.json))
- **React 18.3.1** + **TypeScript 5.8.3** + **Vite 5.4.19** (`@vitejs/plugin-react-swc`)
- **UI & Styling**: Tailwind CSS 3.4.17, Radix UI primitives (`@radix-ui/react-dialog`, `@radix-ui/react-toast`, etc.), `lucide-react` icons, `framer-motion` animations, `embla-carousel-react` for carousels, `recharts` for analytics charts
- **Routing & State**: `react-router-dom` v6.30.1, `@tanstack/react-query` v5.83.0, `axios` v1.16.0, `zod` + `react-hook-form`
- **Testing**: `vitest` v3.2.4, `@testing-library/react` v16.0.0, `jsdom` v28.1.0, `@playwright/test` v1.57.0 (installed; Chromium binary not installed on host)

### Backend ([backend/requirements.txt](../../backend/requirements.txt) & [backend/backend/settings.py](../../backend/backend/settings.py))
- **Django** + **Django REST Framework** (`rest_framework`)
- **Authentication**: `rest_framework_simplejwt` (60-minute access token, 1-day refresh token with rotation and token blacklisting)
- **Filtering & Media**: `django-filter`, `django-cors-headers`, `Pillow` (validated image uploads up to 5 MB for JPEG/PNG/WebP)
- **Database**: PostgreSQL (`django.db.backends.postgresql`, `postgres:16-alpine` in Docker Compose)
- **Email**: SMTP (`smtplib` / Django `EmailBackend`) and Resend HTTP API (`requests`)

---

## 2. Frontend Architecture

- **Entry & Routing**: [frontend/src/App.tsx](../../frontend/src/App.tsx) wraps the app in `ThemeProvider` (`next-themes`, `attribute="class"`, `defaultTheme="system"`, `enableSystem`, `storageKey="farmconnect-theme"`, `enableColorScheme`), `QueryClientProvider`, `TooltipProvider`, `AuthProvider`, `CartProvider`, `ProductProvider`, and `BrowserRouter`, lazy-loading all page components.
- **Theme Engine, Tokens & Navigation Toggle (FC-031A & FC-031B)**:
  - **FC-031A**: Reuses the existing `next-themes` (`^0.3.0`) package (already imported by [sonner.tsx](../../frontend/src/components/ui/sonner.tsx)) so no parallel custom theme context is needed. [frontend/src/index.css](../../frontend/src/index.css) preserves `:root` light tokens, defines matching `.dark` HSL tokens across all semantic, sidebar, and custom variables, and sets `html.dark { color-scheme: dark; }` for native browser controls. [frontend/index.html](../../frontend/index.html) includes a minimal synchronous pre-paint `<script>` reading `farmconnect-theme` / `(prefers-color-scheme: dark)` to prevent theme flash before the Vite JS bundle hydrates.
  - **FC-031B**: Adds reusable [frontend/src/components/ThemeToggle.tsx](../../frontend/src/components/ThemeToggle.tsx) backed solely by `useTheme()` from `next-themes` (no direct `localStorage` access or second context), using shadcn `<Button type="button" variant="ghost" size="icon">` and Lucide `Sun`/`Moon` icons (`aria-hidden="true"`). Handles the pre-mount state (`disabled={!mounted}`, neutral `"Toggle theme"` label) to prevent hydration/initial-render mismatches, then updates `aria-label`, `title`, and `aria-pressed` dynamically (`"Switch to dark theme"` / `"Switch to light theme"`) for both system-derived and explicit user selections. Integrated into [Navbar.tsx](../../frontend/src/components/Navbar.tsx) (placed before the mobile drawer toggle button for 1-tap desktop/mobile access and selector stability), [FarmerLayout.tsx](../../frontend/src/layouts/FarmerLayout.tsx) (header beside Logout), and [AdminLayout.tsx](../../frontend/src/layouts/AdminLayout.tsx) (header beside Logout).
  - **FC-031C1**: Converts [Index.tsx](../../frontend/src/pages/Index.tsx) (root canvas `from-background to-muted/30`, Feature highlight cards `bg-card border-border bg-primary/10 text-primary`, Featured Products `bg-muted/40`, Testimonials `bg-background` / `bg-card` / `bg-muted/40` empty state & `bg-muted` skeletons) and [TestimonialSubmissionModal.tsx](../../frontend/src/components/TestimonialSubmissionModal.tsx) (dark-compatible amber status notice `dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-200`, semantic header icon, focus-visible rings, and unselected stars) to semantic tokens while preserving intentional photographic Hero and deep-emerald Farmer Community CTA branding.
  - **FC-031C-T (Global Design Tokens & Footer Refinement)**: Refines global light/dark HSL tokens in [index.css](../../frontend/src/index.css) and [tailwind.config.ts](../../frontend/tailwind.config.ts) to the Editorial Agricultural Marketplace palette (warm neutral light surfaces, deep green-charcoal dark surfaces, restrained forest-green primary, muted sage secondary, WCAG AA light `--muted-foreground` `30 8% 38%`, plus new `--elevated` and `--footer` / `--footer-foreground` / `--footer-muted` / `--footer-border` tokens). Redesigns [Footer.tsx](../../frontend/src/components/Footer.tsx) to use dedicated footer tokens instead of `bg-primary`, replaces the unsupported "organic / sustainably grown" tagline with factual marketplace wording (*"A marketplace where customers discover produce and connect with the farmers who grow it."*), and preserves existing contact details and links intact.
  - **FC-031C2 & FC-031C2A (Brand Token Architecture, Marketplace Categories & Dark-Mode Contrast Remediation)**: Separates fixed FarmConnect dark leaf brand green (`--brand-green: 146 38% 25%`, `--brand-green-foreground: 40 33% 98%`, `7.93:1` AAA in both light and dark modes) from theme-aware accessible primary text/accent tokens (`--primary: 146 38% 25%` in light; `--primary: 145 28% 64%` pale sage and `--ring: 145 28% 64%` in dark, `6.29:1`–`8.50:1` across backgrounds, cards, elevated surfaces, and `bg-primary/10` pills) in [index.css](../../frontend/src/index.css) and [tailwind.config.ts](../../frontend/tailwind.config.ts). Applies `bg-brand-green text-brand-green-foreground` explicitly to solid brand surfaces in [button.tsx](../../frontend/src/components/ui/button.tsx), [badge.tsx](../../frontend/src/components/ui/badge.tsx), [sonner.tsx](../../frontend/src/components/ui/sonner.tsx), [checkbox.tsx](../../frontend/src/components/ui/checkbox.tsx), [switch.tsx](../../frontend/src/components/ui/switch.tsx), [Navbar.tsx](../../frontend/src/components/Navbar.tsx) (cart badge & avatar), [ShopByCategorySection.tsx](../../frontend/src/components/ShopByCategorySection.tsx) (selection pill), [Marketplace.tsx](../../frontend/src/pages/Marketplace.tsx) (active category), and [CheckoutPage.tsx](../../frontend/src/pages/CheckoutPage.tsx) (step badge), while restoring WCAG AA/AAA dark-mode text contrast for `text-primary` across `Navbar`, `Index`, `ProductCard`, `ShopByCategorySection`, `CategoryProductPreviewModal`, `LoginPage`, `ProductDetails`, `CartPage`, `CheckoutPage`, and Farmer/Admin dashboards without altering business logic.
  - **FC-031C4-CAT (About Us Marketplace Categories Dark-Mode Contrast Fix)**: Fixed invisible category card titles & descriptions (`1.16:1`) in [About.tsx](../../frontend/src/pages/About.tsx) `#products` / `.offer` section (`MARKETPLACE_CATEGORIES`) by adding explicit `.offer-card-title` / `.offer-card-desc` light defaults (`16.10:1` / `6.19:1` on `#ffffff`) and `html.dark` semantic overrides (`hsl(var(--background))`, `hsl(var(--card))`, `hsl(var(--border))`, `hsl(var(--foreground))` `14.02:1`, `hsl(var(--muted-foreground))` `7.95:1`, and fixed `hsl(var(--brand-green))` / `hsl(var(--brand-green-foreground))` `7.93:1` on icons).
  - *(Known limitations: `RegisterPage.tsx` (**FC-031C3**), remaining sections & `.about-page` scoping in `About.tsx` (**FC-031C4**), and dashboards/charts/pastel status badges (**FC-031D**) remain planned — not yet implemented; manual visual UAT for this fix awaits an approved `dev-frontend` rebuild.)*
- **Role Protection**: [frontend/src/components/RoleProtectedRoute.tsx](../../frontend/src/components/RoleProtectedRoute.tsx) waits for profile loading (`isLoading`) before enforcing `customer`, `farmer`, or `admin` role guards.
- **API Client & Auth**:
  - [frontend/src/lib/api-client.ts](../../frontend/src/lib/api-client.ts): Axios instance targeting `VITE_API_URL` (defaults to `/api/v1`). Attaches `Bearer <access>` from `localStorage` (`auth_tokens`) and transparently refreshes expired tokens via `POST /auth/token/refresh/`.
  - [frontend/src/lib/auth-context.tsx](../../frontend/src/lib/auth-context.tsx): Manages `user`, `login`, `register`, `updateProfile` (`PATCH /auth/profile/update/`), and `logout`.
- **Services**:
  - [frontend/src/lib/services/product-service.ts](../../frontend/src/lib/services/product-service.ts): `getProducts`, `getProductBySlug`, `getCategories`, `createProduct`, `deleteProduct`.
  - [frontend/src/lib/services/order-service.ts](../../frontend/src/lib/services/order-service.ts): Customer, admin, and farmer order endpoints, `Order` delivery fields (`delivery_fee`, `delivery_fee_status`, `delivery_fee_effective`, `effective_total`), shared `DELIVERY_TBD_NOTICE` constant, and `formatOrderDeliveryLabel()` helper used across `CartPage.tsx`, `CheckoutPage.tsx`, `CustomerOrders.tsx`, `OrderTracking.tsx`, and `AdminOrders.tsx`.
  - [frontend/src/lib/services/admin-service.ts](../../frontend/src/lib/services/admin-service.ts): `getUsers`, `updateUserRole`, `updateUserStatus`, `getFarmers`, `createFarmer`, `approveFarmer`, `suspendFarmer`, `reactivateFarmer`.
  - [frontend/src/lib/services/review-service.ts](../../frontend/src/lib/services/review-service.ts): Approved testimonials, product reviews, and customer submissions.
  - [frontend/src/lib/services/communications-service.ts](../../frontend/src/lib/services/communications-service.ts): Public Contact Us enquiry submission (`POST /api/v1/communications/contact/`).
- **Key Homepage, Farmer & Admin Components**:
  - [frontend/src/pages/Index.tsx](../../frontend/src/pages/Index.tsx): Hero animations (`HeroCarousel`, `MobileHeroGallery`), [`ShopByCategorySection`](../../frontend/src/components/ShopByCategorySection.tsx), and Featured Products ([`ProductCard`](../../frontend/src/components/ProductCard.tsx)).
  - [frontend/src/pages/About.tsx](../../frontend/src/pages/About.tsx): Factual About Us overview, 7 actual agricultural categories, platform capabilities, 8 controlled-state FAQs matching implemented features (FC-029), consistent `lucide-react` icons (FC-030), and the React-controlled Contact Us enquiry form (`Name`, `Email`, `Subject`, `Message`, client/server validation, loading/duplicate-submit guard, accessible `role="status"`/`role="alert"` live regions, enquiry reference ID `#id`, distinct full-success vs. partial-success warning states when acknowledgement email fails, and light/dark mode styling — FC-032A & FC-032A1). Newsletter subscription remains a client-side stub (not yet implemented).
  - [frontend/src/components/CategoryProductPreviewModal.tsx](../../frontend/src/components/CategoryProductPreviewModal.tsx): Radix Dialog preview modal with `"Shop [Product Name]"` link to `/product/:slug`.
  - [frontend/src/lib/zimbabwe-locations.ts](../../frontend/src/lib/zimbabwe-locations.ts): Town/city centroid lookup for approximate straight-line distance estimation.
  - [frontend/src/layouts/FarmerLayout.tsx](../../frontend/src/layouts/FarmerLayout.tsx), [frontend/src/layouts/AdminLayout.tsx](../../frontend/src/layouts/AdminLayout.tsx) & [frontend/src/components/DashboardSidebar.tsx](../../frontend/src/components/DashboardSidebar.tsx): Collapsible mobile drawer (`< 768px` via `useIsMobile`) and desktop sidebar.
  - [frontend/src/pages/admin/AdminUsers.tsx](../../frontend/src/pages/admin/AdminUsers.tsx): Database-backed User Management table (`>= 768px`) and mobile stacked cards (`< 768px`) with search, role/status filters, pagination, confirmation dialogs, and Super-Admin-gated role/status actions.
  - [frontend/src/pages/admin/AdminFarmers.tsx](../../frontend/src/pages/admin/AdminFarmers.tsx): Database-backed Farmer Management table (`>= 768px`) and mobile stacked cards (`< 768px`) with Add Farmer dialog, Approve/Suspend/Reactivate confirmation workflows, search, status filtering, and pagination.

---

## 3. Backend Architecture & API Endpoints

Root URL routing in [backend/backend/urls.py](../../backend/backend/urls.py):
- `GET /` — API root template (`api_root`)
- `/admin/` — Django Admin
- `/api/v1/auth/` → [backend/users/urls.py](../../backend/users/urls.py)
- `/api/v1/products/` → [backend/products/urls.py](../../backend/products/urls.py)
- `/api/v1/cart/` → [backend/orders/urls.py](../../backend/orders/urls.py)
- `/api/v1/reviews/` → [backend/reviews/urls.py](../../backend/reviews/urls.py)
- `/api/v1/communications/` → [backend/communications/urls.py](../../backend/communications/urls.py)

### Auth & User Endpoints (`/api/v1/auth/`)
| Method | Path | Permission | Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `token/` & `token/refresh/` | Public | SimpleJWT token obtain & refresh |
| `POST` | `register/` | `AllowAny` | Register customer or farmer (`farm_name`, `location` required for farmers); blocks `admin` registration |
| `POST` | `login/` | `AllowAny` | Email + password authentication returning JWT pair + `UserSerializer` |
| `POST` | `logout/` | `IsAuthenticated` | Blacklists refresh token and logs out |
| `GET` | `profile/` | `IsAuthenticated` | Returns current `UserSerializer` (including `farmer_profile` / `customer_profile`) |
| `PUT/PATCH` | `profile/update/` | `IsAuthenticated` | Updates `request.user` (`first_name`, `last_name`, `username`, `phone`, `farmer_profile`, `customer_profile`); rejects privilege fields with `403` |
| `GET` | `admin/users/` | `IsAdmin` | Lists registered users (supports `search` across email/username/full name, `role`, `status`, and optional pagination) |
| `GET/PUT/PATCH/DELETE` | `admin/users/<pk>/` | `IsAdmin` (`DELETE`: `IsSuperAdmin`) | Views/updates non-privileged user profile fields; `DELETE` rejects hard deletion (`400`) to preserve historical orders and directs callers to `/status/` suspension |
| `POST` | `token/refresh/` | `AllowAny` (Valid Refresh JWT) | `ActiveUserTokenRefreshView`: rotates active user tokens cleanly and rejects inactive/suspended accounts (`401`) |
| `PATCH` | `admin/users/<pk>/role/` | `IsSuperAdmin` | Assigns or revokes `general_admin` role; prevents self-demotion and protects Super Admins |
| `PATCH` | `admin/users/<pk>/status/` | `IsAdmin` (`IsSuperAdmin` for admins) | Suspends or reactivates user accounts; protects Super Admins and last active Super Admin |
| `GET` | `admin/audit-logs/` | `IsSuperAdmin` | Read-only paginated list of sanitized `AdminAuditLog` entries |
| `GET/POST` | `admin/farmers/` | `IsAdmin` | List farmers (`search`, `status`, pagination) or register a new farmer (`status='pending'`, no welcome email) |
| `GET` | `admin/farmers/<pk>/` | `IsAdmin` | Retrieve farmer account & profile details (by `User.id`) |
| `PATCH` | `admin/farmers/<pk>/approve/` | `IsAdmin` | Approve a pending farmer (`pending` → `approved`) |
| `PATCH` | `admin/farmers/<pk>/suspend/` | `IsAdmin` | Suspend a farmer (`pending`/`approved` → `suspended`) without changing `User.is_active` |
| `PATCH` | `admin/farmers/<pk>/reactivate/` | `IsAdmin` | Reactivate a suspended farmer (`suspended` → `approved`) without overriding product moderation |
| `POST` | `password-reset/` | `AllowAny` + `PasswordResetRateThrottle` (`5/hour`) | Dispatches password reset link |
| `POST` | `password-reset/confirm/<uidb64>/<token>/` | `AllowAny` | Validates token and sets new password |

### Product & Category Endpoints (`/api/v1/products/`)
| Method | Path | Permission | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | `IsAuthenticatedOrReadOnly` | Lists available active products (`page_size` up to 100); admins may pass `available=all`, `moderation_status` (`all`/`active`/`hidden`/`removed`), and `farmer_id` alongside `search`, `category`, `location`, `price`, `min_price`, `max_price`, `farmer`, `ordering` |
| `POST` | `/` | Farmer (`approved`) or Admin | Creates product (`active`) with unique `slug` and validated image (`ProductImageField`); admins supply approved `farmer_id` and log to `AdminAuditLog` |
| `GET` | `categories/` | `AllowAny` | Lists the 7 approved categories in canonical order (`APPROVED_CATEGORY_SLUGS`) |
| `GET/PUT/PATCH/DELETE` | `<slug>/` | Read: Public (`active` & approved farmer); Write: Owner (`approved`) or Admin | Retrieves, updates, or soft-removes (`moderation_status='removed'`, preserving `OrderItem`/`ProductReview`); blocks editing `removed` items and logs admin edits/removals |
| `PATCH/POST` | `<slug>/hide/` | `IsAdmin` | Transitions `active` -> `hidden` with optional audit reason; removes product from public catalog, search, cart, and checkout |
| `PATCH/POST` | `<slug>/restore/` | `IsAdmin` | Transitions `hidden` -> `active` (rejects `removed` items) while preserving stock and farmer suspension rules |
| `PATCH/POST` | `<slug>/remove/` | `IsAdmin` | Transitions product to `removed` archive state while keeping historical orders and reviews intact |

### Cart & Order Endpoints (`/api/v1/cart/`)
| Method | Path | Permission | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | `IsAuthenticated` | Current customer cart |
| `POST` | `add/` | `IsAuthenticated` | Add item to cart |
| `PUT/PATCH/DELETE` | `items/<product_id>/` | `IsAuthenticated` | Update/remove cart item |
| `GET` | `orders/` | `IsAuthenticated` | List customer orders |
| `POST` | `orders/create/` | `IsAuthenticated` | Create order from cart (`CreateOrderSerializer.create()` calculates produce subtotal server-side, sets `Order.total_amount = subtotal`, `delivery_fee = Decimal('0.00')`, `delivery_fee_status = 'tbd'`, and `Payment.amount = subtotal`) |
| `GET` | `orders/<order_id>/` | `IsAuthenticated` | Order detail (`OrderSerializer` exposes read-only `delivery_fee`, `delivery_fee_status`, `accepted_subtotal`, `pending_subtotal`, `rejected_subtotal`, `delivery_fee_effective`, `effective_total`, and `fulfillment_status`) |
| `PATCH` | `orders/<order_id>/status/` | Admin | Update order status |
| `POST` | `orders/<order_id>/cancel/` | `IsAuthenticated` | Cancel order |
| `GET` | `admin/orders/` | Admin | List all orders |
| `GET` | `farmer/items/` | Farmer or Admin | List order items for `product__farmer=request.user` |
| `PATCH` | `farmer/items/<item_id>/status/` | Owner Farmer | Accept/reject order item (`product__farmer=request.user`) |

**Order Delivery Fee, Financial Calculation & Confirmation Email Contract (FC-01A/B/C/D)**:
- Shared [`calculate_order_financials(order)`](../../backend/orders/models.py) provides a single Decimal-safe source of truth used by both `OrderSerializer._get_financials()` ([backend/orders/serializers.py](../../backend/orders/serializers.py)) and `EmailService.build_order_confirmation_context()` ([backend/backend/email_service.py](../../backend/backend/email_service.py)).
- For new orders (`delivery_fee='0.00'`, `delivery_fee_status='tbd'`), `effective_total` equals `accepted_subtotal + pending_subtotal`, while historical orders backfilled with `delivery_fee > 0` and `delivery_fee_status='included'` retain their persisted delivery charge in `delivery_fee_effective` and `effective_total`.
- When `order.status == 'cancelled'` or all items are `rejected`, `delivery_fee_effective` and `effective_total` serialize as `'0.00'` while preserving persisted `Order.total_amount` and `Order.delivery_fee`.
- **Order Confirmation Email (FC-01D)**: [`create_order`](../../backend/orders/order_views.py) passes Decimal item prices and `order=order` into `EmailService.send_order_confirmation()`, which renders [`order_confirmation.html`](../../backend/backend/templates/emails/order_confirmation.html) via Django `render_to_string` (auto-escaping user-supplied values) alongside a matching plain-text body built from the same context dictionary:
  - **`tbd`**: Displays ordered items (quantity, unit label, unit price, line subtotal), `Items Subtotal`, `Delivery: To be confirmed`, `Order Total (Excludes Delivery)`, and the exact approved notice (*"Delivery arrangements and costs are confirmed with the customer after an order is placed. The displayed items total excludes delivery charges."*).
  - **`included`**: Preserves `Items Subtotal`, `Delivery (Included)`, and `Original Recorded Order Total` without altering historical records.
  - **`confirmed`**: Displays `Items Subtotal`, `Delivery (Confirmed)`, and `Recorded Order Total`, clearly explaining their relationship (and showing `Total Including Confirmed Delivery` whenever the recorded total was produce-only prior to confirmation).
  - **`cancelled` / `all_rejected`**: Preserves `Original Recorded Order Total` and original delivery record while clearly displaying `Effective Amount Owed: $0.00` and status notices (no new cancellation/rejection email triggers were introduced).
  - **Remaining limitations**: No live SMTP/Resend inbox email delivery inspection has been performed for the updated order confirmation email yet; unrelated templates (`welcome.html`, `password_reset.html`, `order_status_update.html`) remain unchanged.
- Frontend cart/checkout ([CartPage.tsx](../../frontend/src/pages/CartPage.tsx), [CheckoutPage.tsx](../../frontend/src/pages/CheckoutPage.tsx)) display `Delivery: To be confirmed` with `DELIVERY_TBD_NOTICE` and exclude unconfirmed delivery from the displayed items total; [CustomerOrders.tsx](../../frontend/src/pages/customer/CustomerOrders.tsx), [OrderTracking.tsx](../../frontend/src/pages/customer/OrderTracking.tsx), and [AdminOrders.tsx](../../frontend/src/pages/admin/AdminOrders.tsx) format delivery per order via `formatOrderDeliveryLabel()`; [FarmerOrders.tsx](../../frontend/src/pages/farmer/FarmerOrders.tsx) and [FarmerDashboard.tsx](../../frontend/src/pages/farmer/FarmerDashboard.tsx) compute farmer earnings strictly from produce `OrderItem.get_cost` and exclude delivery fees.

### Reviews & Testimonials Endpoints (`/api/v1/reviews/`)
| Method | Path | Permission | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `testimonials/` | Public | List approved customer testimonials (`status='approved'`, `consent_public=True`) |
| `POST` | `testimonials/` | `IsCustomer` | Submit or update customer platform testimonial (forced `status='pending'`) |
| `GET` | `testimonials/mine/` | `IsCustomer` | Get logged-in customer's platform testimonial and moderation status |
| `GET` | `products/<slug>/` | Public | List approved reviews and summary metrics (`total_reviews`, `average_rating`) |
| `POST` | `products/<slug>/` | `IsCustomer` | Submit or update product review (forced `status='pending'`) |
| `GET` | `products/<slug>/mine/` | `IsCustomer` | Get logged-in customer's review for this specific product |
| `GET` | `admin/testimonials/` | `IsAdmin` | List all platform testimonials for moderation |
| `PATCH` | `admin/testimonials/<id>/` | `IsAdmin` | Moderate platform testimonial (`approved`/`rejected`/`pending`) |
| `GET` | `admin/products/` | `IsAdmin` | List all product reviews for moderation |
| `PATCH` | `admin/products/<id>/` | `IsAdmin` | Moderate product review (`approved`/`rejected`/`pending`) |

### Communications Endpoints (`/api/v1/communications/`) — FC-032A & FC-032B3
| Method | Path | Permission | Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `contact/` | `AllowAny` (`OptionalJWTAuthentication` + three-tier FC-032A6 throttling: `30/hour` per actual client IP for all requests, `5/hour` per authenticated user ID or per SHA-256 normalised guest email after validation) | Public endpoint supporting guests, logged-out registered users, and authenticated users without a login requirement: enforces `ContactEnquiryIPRateThrottle` (`30/hour` per real client IP via `DRF_NUM_PROXIES`, counting both valid and invalid requests), validates `name`, `email`, `subject`, `message` (rejecting CR/LF/NUL header injection and excessive lengths), then enforces `ContactEnquiryAccountRateThrottle` (`5/hour` per `user.pk`) or `ContactEnquiryGuestEmailRateThrottle` (`5/hour` per trimmed/lowercased SHA-256 email digest) strictly after validation and immediately before saving `ContactEnquiry` in PostgreSQL, links `user` (`SET_NULL`) if a valid JWT is present while keeping `user=None` for guests, logged-out registered users, and expired/invalid JWTs, sends internal support notification (`Reply-To: customer email`) to `CONTACT_NOTIFICATION_EMAIL` (`farmconnect@hpc.ac.zw`) and customer acknowledgement email via auto-escaped Django templates (preserving enquiry reference `#id` in DB, Admin, JSON response, and emails while `About.tsx` displays a simplified success or honest partial-success notification without exposing a visible reference number in the UI), and records delivery status/sanitized error summaries without discarding saved enquiries on email failure |
| `POST` | `newsletter/subscribe/` | `AllowAny` (`OptionalJWTAuthentication` + `30/hour` real-IP throttle + post-validation `3/hour` SHA-256 normalized-email throttle) | Initiates or resends double opt-in newsletter subscription via `NewsletterSubscriber.register_subscription()` (persisting before bounded `8s` email dispatch), sends confirmation email with 24h confirm link and working unsubscribe link (`newsletter_confirmation.{html,txt}`) only when required (zero email for already-confirmed duplicates), persists internal delivery status via a `try/except`-protected conditional update scoped to `(pk, status='pending', confirmation_token_hash)`, and returns one uniform privacy-preserving neutral `200` payload (`{"status": "pending_confirmation", "message": ...}`, omitting `confirmation_email_sent` so SMTP status stays strictly internal) (`FC-032B3`/`FC-032B3A` backend + `FC-032B4`/`FC-032B4A` controlled `About.tsx` `#newsletter` form; `FC-032B6` dev UAT passed; pending release approval) |
| `POST` | `newsletter/confirm/` | `AllowAny` (`30/hour` real-IP throttle; `GET` returns `405`) | Consumes a single-use 24-hour confirmation token via `NewsletterSubscriber.confirm_by_token()`, returning `200 confirmed`, `400 token_expired`, or `400 token_invalid` (`FC-032B3` backend + `FC-032B4` `/newsletter/confirm` explicit-POST confirmation page with URL token scrubbing) |
| `POST` | `newsletter/unsubscribe/` | `AllowAny` (`30/hour` real-IP throttle; `GET` returns `405`) | Unsubscribes via dedicated unsubscribe token using `NewsletterSubscriber.unsubscribe_by_token()` (idempotent `200 unsubscribed` or `400 token_invalid`; clears `confirmed_at` and any pending confirmation token) (`FC-032B3` backend + `FC-032B4` `/newsletter/unsubscribe` explicit-POST unsubscribe page with URL token scrubbing) |

---

## 4. Password Reset & Email-Provider Selection

Configured in [backend/backend/settings.py](../../backend/backend/settings.py#L214-L280) and [backend/backend/email_service.py](../../backend/backend/email_service.py):
- `PASSWORD_RESET_EMAIL_PROVIDER` defaults to `'resend'` and permits `'resend'`, `'smtp'`, or `'django'`.
- Setting `PASSWORD_RESET_EMAIL_PROVIDER=django` when `DEBUG=False` raises `ImproperlyConfigured` at startup — keeping local Gmail SMTP (`EmailBackend` + `backend/.env.development`) strictly isolated to development (`DEBUG=True`).
- Setting `PASSWORD_RESET_EMAIL_PROVIDER=smtp` enables organizational SMTP in production (`DEBUG=False`), reading all SMTP settings strictly from environment variables (`EMAIL_HOST`/`SMTP_SERVER`, `EMAIL_PORT`/`SMTP_PORT`, `EMAIL_HOST_USER`/`SMTP_USERNAME`, `EMAIL_HOST_PASSWORD`/`SMTP_PASSWORD`, `EMAIL_USE_TLS`/`SMTP_USE_TLS`, `EMAIL_USE_SSL`/`SMTP_USE_SSL`, `DEFAULT_FROM_EMAIL`, `EMAIL_TIMEOUT`). `EMAIL_USE_TLS` (STARTTLS, e.g. `587`) and `EMAIL_USE_SSL` (implicit TLS, e.g. `465`) are mutually exclusive and enforced via `ImproperlyConfigured` if both are `True`.
- **Required `backend/.env` variables for production organizational SMTP (`DEBUG=False`)** *(choose either STARTTLS or implicit TLS once confirmed)*:
  - Common required keys: `PASSWORD_RESET_EMAIL_PROVIDER=smtp`, `EMAIL_HOST=<smtp-hostname>`, `EMAIL_HOST_USER=<official-email>`, `EMAIL_HOST_PASSWORD=<smtp-password>`, `DEFAULT_FROM_EMAIL=<official-email>` (optional `EMAIL_TIMEOUT=15`).
  - Option A — STARTTLS (typically port `587`): `EMAIL_PORT=587`, `EMAIL_USE_TLS=True`, `EMAIL_USE_SSL=False`.
  - Option B — Implicit TLS (typically port `465`): `EMAIL_PORT=465`, `EMAIL_USE_TLS=False`, `EMAIL_USE_SSL=True`.
- `PASSWORD_RESET_TIMEOUT = 60 * 60 * 24` (24 hours) and `PasswordResetRateThrottle` limits requests to `5/hour`.
- **Dedicated Contact Us Email Transport & Unified `EmailService` Routing (FC-032A / FC-032A1 / FC-032A4A / FC-032A4D — Deployed to Production in `897ef12`)**: Fixed provider dispatch in [backend/backend/email_service.py](../../backend/backend/email_service.py) so all callers respect `PASSWORD_RESET_EMAIL_PROVIDER` (`'django'` via `EmailMultiAlternatives` in `DEBUG=True`, `'smtp'` via `smtplib.SMTP`/`SMTP_SSL`, or `'resend'` with bounded timeout and PII-free logging), while keeping password-reset provider routing (`django` Gmail SMTP in dev, `EMAIL_TIMEOUT=15s`; organizational SMTP in production) completely unchanged. Added optional dedicated `CONTACT_FORM_*` settings in [backend/backend/settings.py](../../backend/backend/settings.py) (`CONTACT_FORM_EMAIL_PROVIDER`, `CONTACT_FORM_EMAIL_HOST`, `CONTACT_FORM_EMAIL_PORT`, `CONTACT_FORM_EMAIL_USE_TLS`, `CONTACT_FORM_EMAIL_USE_SSL`, `CONTACT_FORM_EMAIL_HOST_USER`, `CONTACT_FORM_EMAIL_HOST_PASSWORD`, `CONTACT_FORM_DEFAULT_FROM_EMAIL`, `CONTACT_FORM_NOTIFICATION_EMAIL`, `CONTACT_FORM_EMAIL_TIMEOUT=8`) with startup and runtime validation (required fields, valid TCP port `1..65535`, positive timeout, mutually exclusive TLS/SSL, distinct SMTP auth user vs. `From` sender) and `_send_contact_email()` transport isolation: when `CONTACT_FORM_EMAIL_PROVIDER` is configured (e.g. `'smtp'` STARTTLS `587` in dev while password reset uses Gmail `'django'`), Contact Us uses the dedicated transport exclusively (never falling back to Gmail on missing/invalid fields); when omitted (as in production `backend/.env`), Contact Us cleanly falls back to standard organizational SMTP (`mails.hpc.ac.zw:465` SSL, account/sender/recipient `farmconnect@hpc.ac.zw`) with `CONTACT_FORM_EMAIL_TIMEOUT=8s`. Also includes RFC 2047 UTF-8 `Header` subject encoding, socket/SMTP timeout classification (`'Email delivery timed out.'`), dynamic timezone timestamp labels (`local_dt.tzname()`), `reply_to` support, `DRF_NUM_PROXIES`, and auto-escaped HTML + plain-text contact templates (`contact_enquiry_notification.{html,txt}`, `contact_enquiry_acknowledgement.{html,txt}`). Deployed to `https://farmconnect.hpc.ac.zw` at commit `897ef12f8c97232bdeb353c5ea9b5e7a9d0263b0` (`2026-12-15`) with `communications.0001_initial` applied and verified via production smoke tests (`ContactEnquiry` `#1`, `HTTP 201` in `5.28s`, both emails accepted as `sent` via `mails.hpc.ac.zw:465` SSL).

---

## 5. Docker Development vs. Production Separation

| Aspect | Development ([docker-compose.dev.yaml](../../docker-compose.dev.yaml)) | Production ([docker-compose.yaml](../../docker-compose.yaml)) |
| :--- | :--- | :--- |
| **Compose Project** | `farmconnect-dev` | `farm-connect` |
| **Env Files** | `./backend/.env.development` (gitignored) | `./.env` & `./backend/.env` (gitignored) |
| **Containers** | `farmconnect-dev-db`, `farmconnect-dev-backend`, `farmconnect-dev-frontend`, `farmconnect-dev-gateway` | `farmconnect-db`, `farmconnect-backend`, `farmconnect-frontend`, `farmconnect-nginx` |
| **Exposed Ports** | `127.0.0.1:18080` (gateway), `127.0.0.1:18000` (backend) | `10.50.103.90:8080` (`farmconnect-nginx` behind CloudPanel reverse proxy) |
| **Volumes** | `farmconnect_dev_postgres_data`, `farmconnect_dev_media` | `postgres_data`, `media_data` |
| **Proxy Config** | [nginx-dev.conf](../../nginx-dev.conf) (`client_max_body_size 6M`) | [nginx-proxy.conf](../../nginx-proxy.conf) (`client_max_body_size 6M`) |

---

## 6. Testing Strategy

- **Backend**:
  - **FC-032A / FC-032A6 Contact Us & FC-032B2–B6 Newsletter Backend Suite (`farmconnect-dev` isolated test DB)**: `communications.tests` (**`59/59`** passed: `28` existing Contact Us tests + `13` newsletter token/model/constraint/stale-instance unit tests + `5` multi-threaded PostgreSQL `TransactionTestCase` concurrency tests + `13` newsletter API/throttling/email/hardening tests) + full `users` suite (**`49/49`** passed) = **`108/108`** passed; `python manage.py check` reported `0 issues`, and `makemigrations --check --dry-run` reported `No changes detected`. Migration `communications.0002_newslettersubscriber` is applied and UAT-verified in `farmconnect_dev` (`FC-032B5`/`FC-032B6`) and remains **unapplied in production `farmconnect_db`**.
- **Frontend**:
  - **TypeScript**: `npx tsc --noEmit` passed (`0` errors).
  - **Vitest + React Testing Library**: **`28` test files, `147` tests passing** (`npx vitest run --maxWorkers=1` on Node `v22.23.4`), including `newsletter-subscription.test.tsx` (`15/15`, covering `About.tsx` controlled newsletter subscription validation, loading/duplicate-submission prevention, neutral success & input clear, `400`/`429`/network error & input preservation, `/newsletter/confirm` & `/newsletter/unsubscribe` missing/expired/invalid/network-retry/same-route token-change reset states, zero auto-POST on load, URL token scrubbing, and canonical omission), `branding-and-navigation.test.tsx` (`8/8`), `contact-enquiry.test.tsx` (`7/7`), and `about-page.test.tsx` (`5/5`).
  - **Production Build**: `npm run build` (`vite build`) passed (`About-BrEs6T4m.js`, `NewsletterConfirmPage-Db50C5-t.js`, `NewsletterUnsubscribePage-EYxTqFYk.js`, `index-Bql_E0MC.css`; all 9 brand assets preserved in `frontend/dist/`).
  - **Development Manual UAT (`farmconnect-dev`, `http://localhost:18080`)**: Rebuilt `dev-backend` and `dev-frontend` (`FC-032B5`) and passed complete end-to-end manual newsletter UAT (`FC-032B6` Stages A–F: real inbox confirmation email, `GET` non-mutation, URL token scrubbing, explicit `POST` confirm, replay rejection, unsubscribe, re-subscription, expired/malformed/unknown tokens, confirmed anti-enumeration check, and Contact Us + password-reset regression checks). **Not yet committed, pushed, or deployed to production.**
- **Live Dev HTTP Integration**: Prior Section 4.6 release verification ran real HTTP requests through `dev-gateway` (`http://127.0.0.1:18080/api/v1/`) (`25/25` passed).
- **Manual UAT & Email Inbox Inspection**: Playwright Chromium binary is not installed on the host. Manual UAT in `farmconnect-dev` passed for Homepage, Homepage metrics, Marketplace, Cart, and About Us navigation; manual browser re-test of the updated **FC-029** About Us page (desktop & mobile) plus authenticated checkout/orders and real inbox email verification remain **still outstanding** prior to production deployment.

---

## 7. Security & Performance Considerations

- **Security**: `UserUpdateSerializer` only updates `request.user`; admin registration is blocked on public `/register/`; uploaded product images are verified via `Pillow` (`image.verify()` + extension-to-format match + 5 MB cap); `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` are `True`; `SECURE_SSL_REDIRECT` is currently `False` (TLS terminated at CloudPanel proxy — **Not yet verified** whether CloudPanel forwards `X-Forwarded-Proto: https` consistently).
- **Performance**: `Product.objects.select_related('farmer', 'farmer__farmer_profile', 'category')` prevents N+1 queries on product listing and detail endpoints; React Query caches category queries (`staleTime: 5 min`) and invalidates `["products"]` / `["product"]` on profile save.

