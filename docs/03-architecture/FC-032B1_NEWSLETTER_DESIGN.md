# FC-032B1 — Newsletter Architecture & Design Specification

**Project**: FarmConnect  
**Feature ID**: `FC-032B` (Design Phase: `FC-032B1`)  
**Status**: Approved — `FC-032B2` Backend Foundation Implemented (Awaiting Independent Review)  
**Date**: 2026-12-16  
**Baseline Commit**: `20ba6e637453dc0e53786754b6795f4e7e3699bf` (branch `kudzai`)  
**Scope**: Design Specification Only — No source code, migrations, environment files, databases, containers, or production infrastructure modified.

---

## 1. Executive Design Summary

This specification defines the end-to-end architecture for FarmConnect's **double opt-in Newsletter Subscription & Unsubscribe** system (`FC-032B`). It extends the existing Django [`communications`](../../backend/communications/) app, `EmailService`, proxy-aware throttling (`DRF_NUM_PROXIES=2`), and React [`About.tsx`](../../frontend/src/pages/About.tsx) frontend while keeping **Contact Us (`FC-032A` / `FC-032A6`)** and **Password Reset** completely untouched.

### Core Invariants
1. **Double opt-in mandatory**: No address becomes an active subscriber until confirmed via a single-use token within **24 hours**.
2. **No GET side effects**: Opening `/newsletter/confirm?token=...` or `/newsletter/unsubscribe?token=...` via `GET` never mutates database state; explicit user-initiated **`POST`** actions perform confirmation and unsubscription, neutralizing email security scanner link-prefetching.
3. **Zero email enumeration**: `POST /api/v1/communications/newsletter/subscribe/` returns a consistent privacy-preserving neutral response (`HTTP 200 OK`) for new, pending-resend, re-subscribing, and already-confirmed addresses.
4. **Hashed, purpose-separated tokens**: Raw confirmation and unsubscribe tokens are generated with 256-bit CSPRNG entropy (`secrets.token_urlsafe(32)`), hashed with domain-separated SHA-256 prefixes before storage, verified in constant time (`hmac.compare_digest`), and never logged or stored in plaintext.
5. **Persist before send**: Subscriber state is committed to PostgreSQL inside `transaction.atomic()` before bounded-timeout SMTP dispatch (`<= 8s`), with delivery status persisted in a `finally` block so single-worker Gunicorn never blocks and failures are reported honestly.
6. **Unsubscribed integrity**: Unsubscribed subscribers are strictly prevented (at both application logic and PostgreSQL `CheckConstraint` level) from remaining marked as confirmed or re-confirming via an older token; re-subscription requires a fresh 24-hour double opt-in.

---

## 2. Newsletter Subscriber Lifecycle Diagram

```mermaid
stateDiagram-v2
    [*] --> pending : POST /subscribe/ (new email)\nGenerate 24h confirm token + unsub token\nSend confirmation email

    pending --> pending : POST /subscribe/ (rate-limited resend)\nRotate confirm token + reset 24h TTL\nSend confirmation email
    pending --> pending : POST /confirm/ (expired > 24h or invalid)\n400 error, no confirmation
    pending --> confirmed : POST /confirm/ (valid token <= 24h)\nSet confirmed_at, clear confirm token
    pending --> unsubscribed : POST /unsubscribe/ (valid unsub token)\nSet unsubscribed_at, clear confirm token

    confirmed --> confirmed : POST /subscribe/ (duplicate)\nNo email sent, neutral 200 response
    confirmed --> unsubscribed : POST /unsubscribe/ (valid unsub token)\nSet unsubscribed_at, clear confirmed_at & confirm token

    unsubscribed --> unsubscribed : POST /unsubscribe/ (idempotent repeat)\n200 unsubscribed response
    unsubscribed --> pending : POST /subscribe/ (fresh opt-in)\nRotate confirm (24h) & unsub tokens, clear unsubscribed_at\nSend confirmation email
```

### State Definitions
| Status | Meaning | `confirmed_at` | `unsubscribed_at` | `confirmation_token_hash` | Receives Future Newsletters? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `pending` | Submitted email; awaiting double opt-in within 24h | `NULL` | `NULL` | Non-empty SHA-256 (expires in 24h) | **No** |
| `confirmed` | Verified opt-in subscriber | Non-null timestamp | `NULL` | `''` (cleared on confirm) | **Yes** |
| `unsubscribed` | Explicitly opted out | `NULL` | Non-null timestamp | `''` (cleared on unsubscribe) | **No** |

---

## 3. Database Model Specification

### Model: `communications.NewsletterSubscriber`
- **App**: `communications` ([`backend/communications/models.py`](../../backend/communications/models.py))
- **Table**: `communications_newslettersubscriber`
- **Migration**: Additive migration `backend/communications/migrations/0002_newslettersubscriber.py` (zero modifications to `ContactEnquiry`).

### Column Schema

| Field | Django Type | Constraints / Defaults | Purpose |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | Primary key | Internal identifier |
| `user` | `ForeignKey(AUTH_USER_MODEL)` | `on_delete=SET_NULL`, `null=True`, `blank=True`, `related_name='newsletter_subscriptions'` | Optional link when subscribed while authenticated (`OptionalJWTAuthentication`) |
| `email` | `EmailField(max_length=254)` | `unique=True`, trimmed & lowercased before save | Normalized subscriber email address |
| `status` | `CharField(max_length=20)` | `choices=('pending', 'confirmed', 'unsubscribed')`, `default='pending'`, `db_index=True` | Authoritative subscription lifecycle state |
| `confirmation_token_hash` | `CharField(max_length=64)` | `blank=True`, `default=''`, `db_index=True` | Domain-separated SHA-256 hex digest of single-use confirmation token |
| `confirmation_expires_at` | `DateTimeField` | `null=True`, `blank=True`, `db_index=True` | UTC expiry timestamp (`now + 24 hours`) for pending confirmation token |
| `confirmation_sent_at` | `DateTimeField` | `null=True`, `blank=True` | Timestamp of last successfully delivered confirmation email |
| `confirmation_email_status` | `CharField(max_length=20)` | `choices=EMAIL_DELIVERY_STATUS_CHOICES` (`pending`/`sent`/`failed`), `default='pending'`, `db_index=True` | Last confirmation email dispatch outcome |
| `confirmation_email_error` | `CharField(max_length=255)` | `blank=True`, `default=''` | Sanitized, non-sensitive error summary from `_sanitize_delivery_error()` |
| `unsubscribe_token_hash` | `CharField(max_length=64)` | `unique=True` | Domain-separated SHA-256 hex digest of dedicated unsubscribe token |
| `confirmed_at` | `DateTimeField` | `null=True`, `blank=True` | Timestamp when double opt-in was confirmed (strictly `NULL` unless `status='confirmed'`) |
| `unsubscribed_at` | `DateTimeField` | `null=True`, `blank=True` | Timestamp when subscriber opted out (strictly non-null when `status='unsubscribed'`) |
| `source` | `CharField(max_length=50)` | `blank=True`, `default='about_page'` | Non-PII acquisition source tag |
| `created_at` | `DateTimeField` | `auto_now_add=True`, `db_index=True` | Initial record creation timestamp |
| `updated_at` | `DateTimeField` | `auto_now=True` | Last record update timestamp |

### PostgreSQL Constraints & Indexes (`Meta`)
1. **Case-insensitive email uniqueness**:
   - `UniqueConstraint(Lower('email'), name='uniq_newsletter_subscriber_lower_email')` — protects against mixed-case duplicates even from direct SQL or Django Admin edits.
2. **Partial unique confirmation token index**:
   - `UniqueConstraint(fields=['confirmation_token_hash'], condition=~Q(confirmation_token_hash=''), name='uniq_newsletter_confirm_token_hash')` — guarantees unique non-empty confirmation hashes while permitting multiple confirmed/unsubscribed rows with `''`.
3. **Unique unsubscribe token index**:
   - `unsubscribe_token_hash = models.CharField(max_length=64, unique=True)` — B-tree unique index for constant-time-verified lookup.
4. **State-integrity check constraints**:
   - `chk_newsletter_confirmed_state`: `Q(status='confirmed', confirmed_at__isnull=False, unsubscribed_at__isnull=True, confirmation_token_hash='', confirmation_expires_at__isnull=True) | ~Q(status='confirmed')`
   - `chk_newsletter_unsubscribed_state`: `Q(status='unsubscribed', unsubscribed_at__isnull=False, confirmed_at__isnull=True, confirmation_token_hash='', confirmation_expires_at__isnull=True) | ~Q(status='unsubscribed')`
   - `chk_newsletter_pending_state`: `Q(status='pending', confirmed_at__isnull=True, unsubscribed_at__isnull=True) | ~Q(status='pending')`

These database constraints make it structurally impossible for an unsubscribed row to remain marked as confirmed or retain a live confirmation token.

### Concurrency-Safe Duplicate Handling
To handle simultaneous double-clicks or parallel requests for the same email without raising HTTP `500 IntegrityError`:
1. Normalize email (`value.strip().lower()`) and reject header-injection characters (`\r`, `\n`, `\x00`) in the serializer.
2. Enter `transaction.atomic()` and run `NewsletterSubscriber.objects.select_for_update().filter(email=normalized_email).first()`.
3. If no row exists, attempt `NewsletterSubscriber.objects.create(...)` inside a nested savepoint (`with transaction.atomic():`).
4. If a concurrent insert triggers `IntegrityError`, catch it cleanly and re-fetch the row with `select_for_update()`, then apply the standard existing-subscriber branch (`pending` resend, `confirmed` no-op, or `unsubscribed` fresh opt-in).
5. Commit the transaction **before** sending any email so PostgreSQL row locks are never held open during network/SMTP I/O.

---

## 4. API Endpoint Contracts

All endpoints live under the existing `/api/v1/communications/` prefix ([`backend/communications/urls.py`](../../backend/communications/urls.py)):

| Method | Path | Auth | Throttling | Mutates State? |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/communications/newsletter/subscribe/` | `OptionalJWTAuthentication` + `AllowAny` | IP (`30/hour`) + Post-validation Email (`3/hour`) | Yes (creates/updates `pending` row) |
| `POST` | `/api/v1/communications/newsletter/confirm/` | `AllowAny` (no JWT required) | IP (`30/hour`) | Yes (`pending` → `confirmed`) |
| `POST` | `/api/v1/communications/newsletter/unsubscribe/` | `AllowAny` (no JWT required) | IP (`30/hour`) | Yes (`confirmed`/`pending` → `unsubscribed`) |

> **Important**: `GET` requests to `/confirm/` and `/unsubscribe/` return `405 Method Not Allowed`. Email links point exclusively to React frontend routes (`/newsletter/confirm?token=...` and `/newsletter/unsubscribe?token=...`), which require an explicit user button click to dispatch the `POST` request.

### 4.1 `POST /api/v1/communications/newsletter/subscribe/`

#### Request
```json
{
  "email": "Customer@Example.com"
}
```

#### Behaviour by Existing State
| Existing Row State | DB Action | Email Sent? | HTTP Status |
| :--- | :--- | :--- | :--- |
| None (new email) | Create `pending` row, store new confirm hash (24h TTL) & new unsub hash | Yes (confirmation email) | `200 OK` |
| `pending` (resend) | Rotate confirm hash & unsub hash, reset 24h TTL, set `confirmation_email_status='pending'` | Yes (confirmation email) | `200 OK` |
| `unsubscribed` (re-subscribe) | Reset `status='pending'`, clear `unsubscribed_at=None` & `confirmed_at=None`, rotate **both** confirm hash (24h TTL) and unsub hash | Yes (confirmation email) | `200 OK` |
| `confirmed` (duplicate) | No DB mutation | **No** (avoids unsolicited email) | `200 OK` |

> **Anti-Enumeration Design (Hardened in `FC-032B3A`)**: Returning `HTTP 200 OK` with the exact same uniform neutral payload (`status` and `message` only; no `confirmation_email_sent` field) across new, pending, re-subscribing, already-confirmed, and SMTP-failure/timeout outcomes ensures neither HTTP status codes nor response bodies reveal whether an email is already subscribed or whether a delivery attempt occurred. Internal SMTP delivery status and sanitized errors remain strictly in PostgreSQL (`confirmation_email_status`, `confirmation_email_error`) and server-side logs.

#### Responses

**Uniform Neutral Response (`200 OK`, all valid unthrottled requests regardless of subscriber state or SMTP outcome)**:
```json
{
  "status": "pending_confirmation",
  "message": "If this email address is eligible to subscribe, a confirmation link has been sent to your inbox. Please check your email within 24 hours to confirm your subscription."
}
```

**Validation Error (`400 Bad Request`)**:
```json
{
  "email": ["Please enter a valid email address."]
}
```

**Rate Limited (`429 Too Many Requests`)**:
```json
{
  "detail": "Request was throttled. Expected available in 3600 seconds."
}
```

---

### 4.2 `POST /api/v1/communications/newsletter/confirm/`

#### Request
```json
{
  "token": "<raw-url-safe-confirmation-token>"
}
```

#### Responses

**Confirmed (`200 OK`)**:
```json
{
  "status": "confirmed",
  "message": "Your FarmConnect newsletter subscription is now confirmed. Thank you for subscribing!"
}
```

**Expired Token (`400 Bad Request`, `confirmation_expires_at <= now`)**:
```json
{
  "code": "token_expired",
  "message": "This confirmation link has expired. Confirmation links are valid for 24 hours. Please enter your email address again to request a new confirmation link."
}
```

**Invalid / Already Used / Wrong-Purpose Token (`400 Bad Request`)**:
```json
{
  "code": "token_invalid",
  "message": "This confirmation link is invalid or has already been used."
}
```

**Validation Error (`400 Bad Request`, missing/blank/overlong token)**:
```json
{
  "token": ["A valid confirmation token is required."]
}
```

---

### 4.3 `POST /api/v1/communications/newsletter/unsubscribe/`

#### Request
```json
{
  "token": "<raw-url-safe-unsubscribe-token>"
}
```

#### Responses

**Unsubscribed — Including Idempotent Repeat (`200 OK`)**:
```json
{
  "status": "unsubscribed",
  "message": "You have been unsubscribed from FarmConnect newsletter updates."
}
```

**Invalid / Wrong-Purpose Token (`400 Bad Request`)**:
```json
{
  "code": "token_invalid",
  "message": "This unsubscribe link is invalid."
}
```

---

## 5. Confirmation & Unsubscribe Token Lifecycle

### Generation & Hashing Utility (`backend/communications/tokens.py`)
- **Entropy**: `raw_token = secrets.token_urlsafe(32)` (256 bits of cryptographic entropy, 43 URL-safe characters).
- **Domain-Separated SHA-256 Hashing**:
  - Confirmation token hash: `hashlib.sha256(f"farmconnect:newsletter:confirm:{raw_token}".encode("utf-8")).hexdigest()`
  - Unsubscribe token hash: `hashlib.sha256(f"farmconnect:newsletter:unsubscribe:{raw_token}".encode("utf-8")).hexdigest()`
  - Purpose separation ensures a confirmation token can never validate against `/unsubscribe/` and an unsubscribe token can never validate against `/confirm/`.
- **Constant-Time Verification**:
  - Serializer bounds raw token length (`min_length=16`, `max_length=128`, rejects whitespace/control chars).
  - View computes the purpose-specific SHA-256 digest, queries PostgreSQL by exact indexed hash under `select_for_update()`, and asserts `hmac.compare_digest(subscriber.<hash_field>, computed_hash)` before mutating state.
- **24-Hour Expiry & Single-Use Invalidation**:
  - `NEWSLETTER_CONFIRMATION_TTL = timedelta(hours=24)` (constant in `tokens.py` / `settings.py`).
  - On confirmation: `confirmation_token_hash = ''`, `confirmation_expires_at = None`, `status = 'confirmed'`, `confirmed_at = now`. Any subsequent replay of the link immediately returns `400 token_invalid`.
  - On expired attempt (`timezone.now() >= confirmation_expires_at`): returns `400 token_expired`, never confirms, and clears the expired token fields (`confirmation_token_hash = ''`, `confirmation_expires_at = None`) so expired tokens cannot linger.
  - On resend (`pending` → `pending`): overwrites `confirmation_token_hash` and resets `confirmation_expires_at = now + 24h`, immediately invalidating older links.
- **Unsubscribe Token Lifecycle**:
  - Created alongside the subscriber row so the confirmation email itself includes a working unsubscribe link (allowing unintended recipients to opt out immediately, which also clears the pending confirmation token).
  - Remains valid across `pending` → `confirmed` → `unsubscribed` so repeat clicks are safely idempotent.
  - Rotated when an `unsubscribed` user initiates a fresh re-subscription (`unsubscribed` → `pending`), ensuring an old email's unsubscribe link from a prior subscription cycle cannot silently cancel a newer subscription.
- **Zero Secret Leakage**: Raw tokens exist only in memory during request processing to render the confirmation email and are never logged, stored in plaintext, or returned in any HTTP response or Django Admin view.

---

## 6. Rate-Limiting Strategy

Follows the verified **FC-032A6** shared-NAT architecture (`DRF_NUM_PROXIES=2` in production for `CloudPanel (192.168.50.119) → farmconnect-nginx → Gunicorn/Django`, single-proxy `1` in `farmconnect-dev`) without altering any existing Contact Us or Password Reset throttle classes or rates.

### Reusable Proxy Extraction
Extract the verified `get_ident()` implementation from `ContactEnquiryIPRateThrottle` into a shared internal base class (`TrustedProxyIPRateThrottle`) in [`backend/communications/throttles.py`](../../backend/communications/throttles.py), keeping `ContactEnquiryIPRateThrottle`, `ContactEnquiryRateThrottle`, `ContactEnquiryAccountRateThrottle`, and `ContactEnquiryGuestEmailRateThrottle` behaviorally identical.

### New Newsletter Throttle Classes & Rates
| Throttle Class | Scope | Rate | Applied When | Cache Key Design |
| :--- | :--- | :--- | :--- | :--- |
| `NewsletterSubscribeIPRateThrottle` | `newsletter_subscribe_ip` | `30/hour` | View-level on `POST /newsletter/subscribe/` (valid & invalid requests) | `DRF_NUM_PROXIES`-extracted real client IP |
| `NewsletterSubscribeEmailRateThrottle` | `newsletter_subscribe_email` | `3/hour` | Post-validation, pre-DB-write on `POST /newsletter/subscribe/` | `email_<sha256(trimmed_lower_email)>` (no PII in cache key) |
| `NewsletterActionIPRateThrottle` | `newsletter_action_ip` | `30/hour` | View-level on `POST /newsletter/confirm/` and `POST /newsletter/unsubscribe/` | `DRF_NUM_PROXIES`-extracted real client IP |

### Why These Limits Work for FarmConnect
- **Shared NAT protection**: Campus/office visitors sharing `192.168.50.1` (~82% of observed production traffic) share a `30/hour` IP ceiling instead of locking out after 3–5 visitors.
- **Inbox-bombing protection**: Any single email address can receive at most `3` confirmation/resend emails per hour regardless of source IP, while invalid `400` typos never consume the per-email quota.
- **Cache note**: Production runs single-worker synchronous Gunicorn with Django's `LocMemCache` (sufficient today; if `--workers > 1` is ever adopted, migrating to `DatabaseCache` applies globally to all throttles).

---

## 7. Email Delivery & Failure-Handling Strategy

### Email Transport Reuse
Extend [`EmailService`](../../backend/backend/email_service.py) with a dedicated `send_newsletter_confirmation(subscriber, confirm_url, unsubscribe_url, timeout=None)` method:
- **Bounded timeout**: `NEWSLETTER_EMAIL_TIMEOUT = 8` seconds (configurable via env, positive integer validation, defaulting to `8s` so Gunicorn's 30s default worker timeout is never threatened).
- **Transport routing**:
  - Reuses existing `send_email_smtp()`, `send_email_django()` (`DEBUG=True` only), and `send_email_resend()` primitives with RFC 2047 UTF-8 subject encoding, CR/LF/NUL header sanitization, and PII-free error logging.
  - **Production (`DEBUG=False`)**: Uses the live verified organizational SMTP configuration (`mails.hpc.ac.zw:465` SSL, `DEFAULT_FROM_EMAIL=farmconnect@hpc.ac.zw`) with zero changes to `backend/.env`.
  - **Development (`DEBUG=True`)**: Supports optional `NEWSLETTER_EMAIL_*` overrides or falls back cleanly according to Decision #1 in Section 12, without modifying password-reset (`django` Gmail) or Contact Us (`CONTACT_FORM_*`) behavior.
- **Link Construction**:
  - Uses `settings.FRONTEND_URL.rstrip('/')` (`https://farmconnect.hpc.ac.zw` in production via `docker-compose.yaml`; `http://localhost:18080` in `backend/.env.development`):
    - Confirmation URL: `{FRONTEND_URL}/newsletter/confirm?token={quote(raw_confirm_token)}`
    - Unsubscribe URL: `{FRONTEND_URL}/newsletter/unsubscribe?token={quote(raw_unsubscribe_token)}`

### Email Templates (Auto-Escaped HTML + Plain Text)
Follow FarmConnect's `#28583d` editorial email styling from [`contact_enquiry_acknowledgement.html`](../../backend/backend/templates/emails/contact_enquiry_acknowledgement.html):
1. `backend/backend/templates/emails/newsletter_confirmation.html`
2. `backend/backend/templates/emails/newsletter_confirmation.txt`

#### Required Template Content
- **Subject**: `Confirm your FarmConnect newsletter subscription`
- **Body**:
  - Clear explanation that a request was made to subscribe this email to FarmConnect marketplace updates.
  - Prominent **"Confirm Subscription"** CTA button + full fallback plain URL (`confirm_url`).
  - Explicit notice that the confirmation link **expires in 24 hours** and that no subscription occurs unless confirmed.
  - Clear, working **"Unsubscribe"** link (`unsubscribe_url`) for recipients who did not request the email or wish to opt out immediately.
  - Support contact address (`farmconnect@hpc.ac.zw`) and FarmConnect footer.
  - Zero raw tokens logged; zero unapproved delivery or response-time claims.

### Persistence & Failure Handling
1. Persist `NewsletterSubscriber` (`status='pending'`, hashed tokens, 24h expiry, `confirmation_email_status='pending'`) inside `transaction.atomic()` **before** invoking `email_service`.
2. Dispatch confirmation email inside `try / except / finally`:
   - On success: set `confirmation_email_status='sent'`, `confirmation_sent_at=timezone.now()`, `confirmation_email_error=''`.
   - On provider failure or unexpected exception: set `confirmation_email_status='failed'`, `confirmation_email_error=_sanitize_delivery_error(...)`, log non-PII error referencing only `subscriber.pk`.
   - In `finally`, persist delivery status via a conditional update scoped strictly to the exact pending token cycle (`NewsletterSubscriber.objects.filter(pk=subscriber.pk, status='pending', confirmation_token_hash=subscriber.confirmation_token_hash).update(**update_kwargs)`) wrapped in its own `try / except Exception:` guard that logs only `subscriber.pk`. This ensures records never remain stuck in `pending` after handled failures, transient DB errors cannot mask the delivery outcome or return `HTTP 500`, and an older in-flight attempt cannot overwrite a newer resend cycle or a confirmed/unsubscribed row.
3. Regardless of whether SMTP succeeded, failed, or timed out (or the address was already confirmed), return the same uniform neutral `HTTP 200 OK` payload (`status: "pending_confirmation"`, `message: ...`) without exposing `confirmation_email_sent` or internal delivery errors. Because an unconfirmed row remains `pending`, retrying the form later rotates the token and retries dispatch cleanly.

---

## 8. Frontend Page & Component Design

### 8.1 Newsletter Subscription Form ([`frontend/src/pages/About.tsx`](../../frontend/src/pages/About.tsx))
- Add `id="newsletter"` to `<section className="newsletter" id="newsletter">` with `#newsletter { scroll-margin-top: 80px; }` for clean anchor navigation from expired-link / re-subscribe CTAs.
- Replace uncontrolled `subscribeNewsletter` DOM queries with controlled React state:
  - `newsletterEmail`, `newsletterError`, `newsletterFeedback` (`idle` | `success` | `error`), `isSubmittingNewsletter` + synchronous `useRef` guard to prevent duplicate rapid submissions.
- Client-side validation (`noValidate` on `<form>`): trimmed non-empty check, `EMAIL_PATTERN`, max `254` characters.
- Honest, accessible UI feedback:
  - **Loading**: Disable button and show `"Subscribing..."`.
  - **Success (`HTTP 200 OK`)**: Clear input; render `role="status"` live banner with high-contrast styling (e.g., readable white/tinted card banner inside `.newsletter` instead of invisible `#2e7a32` on green) displaying the uniform neutral pending-confirmation message returned by the API (*"If this email address is eligible to subscribe, a confirmation link has been sent to your inbox. Please check your email within 24 hours to confirm your subscription."*).
  - **Validation (`400`) / Rate-limit (`429`) / Network Error**: Preserve entered email; render `role="alert"` banner with clear actionable error (zero internal error leakage).
- Dark & light theme compatibility: Ensure input surface, placeholder, button, focus ring, and feedback banners achieve WCAG AA contrast in both light and dark themes.

### 8.2 Dedicated Confirmation Page (`frontend/src/pages/NewsletterConfirmPage.tsx`)
- **Route**: `/newsletter/confirm` (lazy-loaded in [`App.tsx`](../../frontend/src/App.tsx); wrapped in `Navbar` + `Footer`; automatically excluded from canonical tags by [`RouteCanonical.tsx`](../../frontend/src/components/RouteCanonical.tsx)).
- **Interaction Flow (Zero Auto-Mutation on GET)**:
  1. Reads `token` from `useSearchParams().get("token")?.trim()`.
  2. If missing/empty: displays honest invalid-link card with link to `/about#newsletter`.
  3. If present: displays FarmConnect branded card (*"Confirm Your Newsletter Subscription"*) with an explicit **"Confirm Subscription"** button (`type="button"`).
  4. Clicking **"Confirm Subscription"** sends `POST /api/v1/communications/newsletter/confirm/` with `{ token }`, showing loading state and preventing duplicate clicks.
  5. **States**:
     - `confirmed` (`200`): Success icon + message + links to `/marketplace` and `/`.
     - `token_expired` (`400`): Honest expiry notice (24-hour window) + direct **"Request a New Confirmation Link"** button linking to `/about#newsletter`.
     - `token_invalid` (`400`): Honest invalid/already-used message + link to `/about#newsletter`.
     - `429` / network error: Honest retryable error banner without clearing token.

### 8.3 Dedicated Unsubscribe Page (`frontend/src/pages/NewsletterUnsubscribePage.tsx`)
- **Route**: `/newsletter/unsubscribe` (lazy-loaded in [`App.tsx`](../../frontend/src/App.tsx); wrapped in `Navbar` + `Footer`; excluded from canonical tags).
- **Interaction Flow (Zero Auto-Mutation on GET)**:
  1. Reads `token` from `useSearchParams().get("token")?.trim()`.
  2. If missing/empty: displays honest invalid-link notice.
  3. If present: displays FarmConnect branded card (*"Unsubscribe from FarmConnect Updates"*) with an explicit **"Confirm Unsubscribe"** button.
  4. Clicking **"Confirm Unsubscribe"** sends `POST /api/v1/communications/newsletter/unsubscribe/` with `{ token }`.
  5. **States**:
     - `unsubscribed` (`200`, idempotent): Clear confirmation (*"You have been unsubscribed from FarmConnect newsletter updates."*) + optional link to `/about#newsletter` explaining re-subscribing later requires a fresh confirmation.
     - `token_invalid` (`400`): Honest invalid-link error + link to `/about#contact` for support.
     - `429` / network error: Honest retryable error.

### 8.4 Service Layer ([`frontend/src/lib/services/communications-service.ts`](../../frontend/src/lib/services/communications-service.ts))
Add typed methods without modifying `submitContactEnquiry`:
- `subscribeNewsletter(payload: { email: string }): Promise<NewsletterSubscribeResponse>`
- `confirmNewsletterSubscription(payload: { token: string }): Promise<NewsletterActionResponse>`
- `unsubscribeNewsletter(payload: { token: string }): Promise<NewsletterActionResponse>`

---

## 9. Security & Privacy Threat Assessment

| Threat | Risk | Concrete Mitigation in This Design |
| :--- | :--- | :--- |
| **Email enumeration** (attacker probing whether an address is subscribed) | Medium | Identical `HTTP 200 OK` status and neutral message for new, pending, re-subscribing, and already-confirmed emails; no duplicate email sent to already-confirmed addresses. |
| **Email scanner link-prefetching** (Microsoft Safe Links / corporate gateways opening `GET` URLs) | High | Confirmation and unsubscribe backend endpoints accept **`POST` only** (`GET` returns `405`); frontend pages require an explicit button click before issuing `POST`. |
| **Token theft via DB read / logs** | High | Only domain-separated SHA-256 hashes stored in PostgreSQL; raw tokens never logged, never returned in API/Admin responses, and exist only transiently in memory during email rendering. |
| **Token replay after confirmation or unsubscribe** | High | `confirmation_token_hash` and `confirmation_expires_at` are cleared to `''` / `NULL` upon confirmation, expiration, or unsubscribe; resend rotates hash immediately. |
| **Cross-purpose token abuse** (confirm token used to unsubscribe or vice versa) | Medium | Distinct DB columns + domain-separated SHA-256 prefixes (`farmconnect:newsletter:confirm:` vs `farmconnect:newsletter:unsubscribe:`). |
| **Stale unsubscribe link cancelling a later re-subscription** | Low–Med | `unsubscribe_token_hash` is rotated when an `unsubscribed` address begins a fresh `pending` opt-in cycle. |
| **Brute-force / timing attacks on tokens** | Medium | 256-bit `secrets.token_urlsafe(32)` entropy + `hmac.compare_digest` verification + `30/hour` IP throttling on `/confirm/` and `/unsubscribe/`. |
| **Inbox bombing / shared-NAT lockout** | High | Dual throttling: `30/hour` per real client IP (`DRF_NUM_PROXIES=2`) + `3/hour` per SHA-256 normalized email applied post-validation. |
| **Email header injection (`\r`, `\n`, `\x00`)** | High | Rejected at serializer `to_internal_value()` / `validate_email()` AND stripped in `EmailService._clean_header_value()`. |
| **Gunicorn single-worker starvation on slow SMTP** | High | Bounded `NEWSLETTER_EMAIL_TIMEOUT=8s` (well inside Gunicorn's 30s timeout); DB transaction committed prior to network I/O. |
| **Duplicate-submit race condition (`IntegrityError`)** | Medium | `select_for_update()` + nested savepoint `IntegrityError` retry inside `transaction.atomic()`. |
| **Unsubscribed user left marked confirmed** | High | Explicit clearing of `confirmed_at` and confirmation token + PostgreSQL `CheckConstraint`s enforcing mutually exclusive state invariants. |

---

## 10. Test Strategy & Acceptance Criteria

### 10.1 Backend Test Matrix (`backend/communications/tests.py`)
1. **Model & Constraints**:
   - Email normalization & case-insensitive uniqueness (`User@Example.COM` vs `user@example.com`).
   - DB check constraints reject invalid combinations (`confirmed` without `confirmed_at`, `unsubscribed` with `confirmed_at` or non-empty confirmation token).
2. **Subscribe Endpoint (`POST /newsletter/subscribe/`)**:
   - Valid new email creates `pending` subscriber, stores SHA-256 hashes (not raw tokens), sets 24h expiry, sends 1 confirmation email containing both confirm & unsubscribe links, returns `200` neutral payload.
   - Validation rejects blank, malformed, `>254` char, and CR/LF/NUL emails (`400`, zero DB rows, zero email).
   - Pending resend rotates confirmation token (invalidating prior token), extends 24h TTL, sends fresh email, returns `200` neutral payload.
   - Already-confirmed duplicate returns identical `200` neutral payload, leaves DB untouched, and sends **zero** email.
   - Previously unsubscribed email transitions back to `pending`, rotates both tokens, clears `unsubscribed_at`, sends confirmation email, and requires fresh confirmation before becoming `confirmed`.
   - Authenticated user links `user` (`SET_NULL`); expired/malformed JWT still succeeds as guest (`user=None`).
   - SMTP failure / socket timeout preserves `pending` subscriber, persists `confirmation_email_status='failed'` and sanitized error via a guarded, pending-token-cycle-scoped update in `finally`, returns the same uniform neutral `200` payload (`status` + `message` only, no `confirmation_email_sent`), and leaks zero SMTP/DB internals; DB status-update failures are caught/logged safely without returning `500`, and stale delivery attempts affect `0` rows when the token cycle rotated or the subscriber confirmed/unsubscribed.
   - Concurrency / `IntegrityError` race-condition simulation handles simultaneous subscribe cleanly without `500`.
3. **Confirm Endpoint (`POST /newsletter/confirm/`)**:
   - `GET` returns `405 Method Not Allowed`.
   - Valid token within 24h sets `status='confirmed'`, sets `confirmed_at`, clears `confirmation_token_hash` & `confirmation_expires_at`, returns `200`.
   - Replaying the same token returns `400 token_invalid`.
   - Token older than 24h returns `400 token_expired`, keeps subscriber non-confirmed.
   - Unsubscribe token submitted to `/confirm/` returns `400 token_invalid`.
4. **Unsubscribe Endpoint (`POST /newsletter/unsubscribe/`)**:
   - `GET` returns `405 Method Not Allowed`.
   - Valid unsubscribe token for `confirmed` subscriber sets `status='unsubscribed'`, sets `unsubscribed_at`, clears `confirmed_at`, returns `200`.
   - Valid unsubscribe token for `pending` subscriber sets `status='unsubscribed'`, clears pending confirmation token (confirm link can no longer confirm), returns `200`.
   - Repeat unsubscribe is idempotent (`200`).
   - Confirmation token submitted to `/unsubscribe/` returns `400 token_invalid`.
5. **Throttling & Proxy Isolation**:
   - Two visitors behind shared NAT (`192.168.50.1` via 2-hop `DRF_NUM_PROXIES=2`) can subscribe independently; invalid `400`s do not consume per-email `3/hour` quota; 4th subscribe/resend for same email returns `429`; `31st` request from same IP returns `429`.
6. **Regression**:
   - All existing `ContactEnquiry` (`28`) and `users` (`49`) tests continue passing unchanged (`77/77` + new newsletter tests).

### 10.2 Frontend Test Matrix (`frontend/src/test/newsletter-subscription.test.tsx`)
1. Controlled newsletter form on `About.tsx`: validates empty/invalid email client-side before calling API, shows loading state & prevents duplicate submissions, clears input and displays the uniform neutral pending-confirmation banner on `HTTP 200`, displays error & preserves email on `400`/`429`/network errors.
2. `NewsletterConfirmPage`: mounting with `?token=...` does **not** fire any API call automatically; clicking **"Confirm Subscription"** calls `POST /newsletter/confirm/` and renders `confirmed`, `token_expired`, `token_invalid`, and missing-token states accurately.
3. `NewsletterUnsubscribePage`: mounting with `?token=...` does **not** fire any API call automatically; clicking **"Confirm Unsubscribe"** calls `POST /newsletter/unsubscribe/` and renders `unsubscribed`, `token_invalid`, and missing-token states accurately.
4. Regression: Full `npx tsc --noEmit`, `npx vitest run --maxWorkers=1`, and `npm run build` pass with zero errors.

### 10.3 Acceptance Criteria (Verified in `farmconnect-dev` — `FC-032B2` through `FC-032B6`)
- [x] Double opt-in enforced end-to-end; unconfirmed emails never marked `confirmed`.
- [x] Confirmation links expire strictly after 24 hours and are single-use.
- [x] Duplicate confirmed subscriptions return privacy-preserving neutral responses with zero unsolicited email.
- [x] Pending resends work up to rate limits; previously unsubscribed addresses require fresh confirmation.
- [x] Opening `GET` links never mutates subscriber status; explicit `POST` actions perform confirmation and unsubscription.
- [x] Tokens are hashed (SHA-256, domain-separated), never stored or logged in plaintext, and verified in constant time.
- [x] Unsubscribe works cleanly from both confirmation emails and dedicated page, and unsubscribed rows cannot remain marked confirmed.
- [x] Contact Us (`FC-032A`/`FC-032A6`) and Password Reset behavior remain 100% unchanged.

---

## 11. File-Level Implementation Plan (Phased)

| Phase | Scope | Exact Files |
| :--- | :--- | :--- |
| **FC-032B2 / FC-032B2A** | Backend foundation & concurrency hardening (`NewsletterSubscriber` model, additive migration `0002`, domain-separated SHA-256 `tokens.py`, `NewsletterSubscriberAdmin`, `FRONTEND_URL` fallback, unit & multi-threaded PostgreSQL concurrency tests) | **Create**: `backend/communications/tokens.py`, `backend/communications/migrations/0002_newslettersubscriber.py` <br> **Modify**: `backend/communications/{models,admin,tests}.py`, `backend/backend/settings.py`, `backend/.env.example` |
| **FC-032B3 / FC-032B3A** | API endpoints, shared-NAT IP/email throttling, confirmation email delivery & templates, plus privacy and delivery-status persistence hardening | **Create**: `backend/backend/templates/emails/newsletter_confirmation.{html,txt}` <br> **Modify**: `backend/communications/{serializers,throttles,api_views,urls,tests}.py`, `backend/backend/{settings,email_service}.py` |
| **FC-032B4** | Frontend integration (typed service methods, controlled `About.tsx` newsletter form, `/newsletter/confirm` & `/newsletter/unsubscribe` pages with URL token scrubbing & explicit POST confirmation, routes, and Vitest tests) | **Create**: `frontend/src/pages/NewsletterConfirmPage.tsx`, `frontend/src/pages/NewsletterUnsubscribePage.tsx`, `frontend/src/test/newsletter-subscription.test.tsx` <br> **Modify**: `frontend/src/lib/services/communications-service.ts`, `frontend/src/pages/About.tsx`, `frontend/src/App.tsx` |
| **Manual UAT & Release** | Isolated `farmconnect-dev` migration `0002`, dev container rebuild, manual end-to-end UAT (real inbox & browser verification), and controlled release | Operational verification only (requires separate authorisation) |

---

## 12. Implementation Readiness Assessment & Unresolved Decisions

### Readiness Assessment
**READY FOR IMPLEMENTATION (`FC-032B2`)** once the 3 minor configuration/policy points below are confirmed. No architectural blockers, no breaking schema changes, and zero impact on Contact Us or Password Reset.

### Approved Decisions (Signed Off 2026-12-16)
1. **Email Transport Routing**: Reuse the existing organisational SMTP transport for newsletter delivery without modifying Contact Us or password-reset behaviour.
2. **`FRONTEND_URL` Fallback Default**: Updated the unset-env fallback in [`backend/backend/settings.py`](../../backend/backend/settings.py#L58) (and `backend/.env.example`) from `'https://farmconnect.zchpc.ac.zw'` to `'https://farmconnect.hpc.ac.zw'` after inspecting all consumers (`users/api_views.py` left untouched; `49/49` `users` tests passed).
3. **Django Admin Retention Policy**: Registered `NewsletterSubscriberAdmin` with read-only token digest/status/timestamp fields and `has_add_permission=False`, without introducing any automatic retention or deletion policy.
4. **Pending-Resend Unsubscribe Token Rotation**: Because raw tokens are never persisted in PostgreSQL, `prepare_pending_confirmation()` rotates both `confirmation_token_hash` and `unsubscribe_token_hash` on `pending` resends (as well as `unsubscribed` fresh opt-ins) so every confirmation email carries a valid working unsubscribe link.
