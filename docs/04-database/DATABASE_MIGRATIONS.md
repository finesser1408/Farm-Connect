# Database Migrations — FarmConnect

## 1. Existing Django Migration History (Verified)

| App | Migration | Purpose |
| :--- | :--- | :--- |
| `users` | `0001_initial` | Creates `User`, `FarmerProfile`, `CustomerProfile` (including `FarmerProfile.location`) |
| `users` | `0002_alter_user_user_type` | Updates `User.user_type` choices |
| `users` | `0003_rename_bio_farmerprofile_description` | Renames `FarmerProfile.bio` -> `description` |
| `users` | `0004_alter_user_managers` | Sets `FarmConnectUserManager` (`use_in_migrations = False`) |
| `users` | `0005_adminauditlog` | Creates `AdminAuditLog` table in dev (`farmconnect-dev-db` only; prod migration pending final approval) |
| `users` | `0006_farmerprofile_status_farmerprofile_status_reason_and_more` | Adds `FarmerProfile.status`, `status_reason`, `status_updated_at`, `status_updated_by` and sets existing farmers to `approved` via `RunPython` (dev DB only) |
| `products` | `0001_initial` | Creates `Category` and `Product` |
| `products` | `0002_initial` | Links `Product.farmer` FK to `users.User` |
| `products` | `0003_alter_product_image_alter_product_stock` | Alters `Product.image` and `Product.stock` |
| `products` | `0004_seed_approved_categories` | Data migration seeding the 7 approved categories (`vegetables`, `fruits`, `grains-and-cereals`, `legumes-and-pulses`, `root-and-tuber-crops`, `oilseeds`, `livestock-and-poultry`) |
| `products` | `0005_product_moderated_at_product_moderated_by_and_more` | Adds `moderation_status` (`default='active'`, indexed), `moderated_by`, `moderated_at`, `moderation_reason` (applied strictly to `farmconnect-dev-db`) |
| `products` | `0006_alter_product_farmer` | Changes `Product.farmer` `on_delete` to `PROTECT` (`sqlmigrate` is SQL no-op; dev DB only) |
| `orders` | `0001_initial`, `0002_initial`, `0003_initial` | Creates `Order` and `OrderItem` |
| `orders` | `0004_order_phone_orderitem_status_cart_cartitem` | Adds `Order.phone`, `OrderItem.status`, `Cart`, and `CartItem` |
| `orders` | `0005_alter_order_customer_alter_orderitem_product` | Changes `Order.customer` & `OrderItem.product` `on_delete` to `PROTECT` (`sqlmigrate` is SQL no-op; dev DB only) |
| `payments` | `0001_initial` | Creates `Payment` |
| `reviews` | `0001_initial` | Creates `PlatformTestimonial` and `ProductReview` with uniqueness constraints |
| `reviews` | `0002_alter_productreview_customer_and_more` | Changes `ProductReview.customer` & `ProductReview.product` `on_delete` to `PROTECT` (`sqlmigrate` is SQL no-op; dev DB only) |
| `communications` | `0001_initial` | Additive migration creating `ContactEnquiry` (`FC-032A`; applied to both `farmconnect_dev` and production `farmconnect_db`) |
| `communications` | `0002_newslettersubscriber` | Additive, reversible migration creating `NewsletterSubscriber` with case-insensitive `Lower('email')` uniqueness, partial confirmation token uniqueness, and 6 lifecycle `CheckConstraint`s (`FC-032B2`–`FC-032B8`; applied in `farmconnect_dev` during `FC-032B5` and **applied to production `farmconnect_db` on 17 December 2026** for release `e7415a850a65c9ec261ff67365d4b23915f38bb4` after verified backup `/home/farm-connect/backups/farmconnect_prod_pre_e7415a8_20261217_1016.dump`; live production UAT Stages A–C passed) |

Current status: `makemigrations --check --dry-run` reports **No changes detected**.

---

## 2. Schema Versioning & Development Procedure

1. Modify models in `backend/<app>/models.py`.
2. Generate migrations inside `dev-backend`:
   ```bash
   docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py makemigrations
   ```
3. Inspect the generated migration file for destructive operations (`RemoveField`, `DeleteModel`, non-nullable fields without defaults).
4. Apply and test against `dev-database`:
   ```bash
   docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py migrate
   docker compose -p farmconnect-dev --env-file ./backend/.env.development -f docker-compose.dev.yaml run --rm --no-deps dev-backend python manage.py test
   ```

---

## 3. Production Migration Approval & Rollback Precautions

- **Approval Required**: Never run `migrate` against `farmconnect-db` (`docker-compose.yaml`) without explicit user approval.
- **Backward Compatibility**: Prefer additive/nullable columns first when deploying across running containers; avoid dropping columns still referenced by running code.
- **Pre-Migration Backup**: Take a `pg_dump` backup of `farmconnect-db` before any destructive or data-altering production migration.
- **Rollback**: Use `python manage.py migrate <app> <previous_migration_name>` only if the migration is reversible; restore from `pg_dump` if data was transformed irreversibly.
- **Never** run `docker compose down -v` or delete `postgres_data`.

## 4. Verified Production Migration Record — FC-032B (`2026-12-17`)

- **Production URL**: `https://farmconnect.hpc.ac.zw`
- **Release SHA**: `e7415a850a65c9ec261ff67365d4b23915f38bb4`
- **Migration Applied**: `communications.0002_newslettersubscriber` on `farmconnect_db` (all 6 check constraints and 2 custom unique indexes verified)
- **Pre-Migration Backup**: `/home/farm-connect/backups/farmconnect_prod_pre_e7415a8_20261217_1016.dump` (`121,487` bytes, `chmod 600`, `pg_restore --list` verified `245` TOC items)
- **Backup SHA-256**: `da626d67c747996256549de9b0611f66503fa72417bc798c0258e59b3f597320`
- **Active Production Images**: Backend `6e14ca2edc82` (`farmconnect-backend`), Frontend `a0e4a21f1e07` (`farmconnect-frontend`); `farmconnect-db` and `farmconnect-nginx` untouched
- **Preserved Rollback Image Tags**: `farm-connect-backend:rollback-919c2a4` (`ec4120680ebe`), `farm-connect-frontend:rollback-20ba6e6` (`3b76139ea0a5`)
- **Post-Migration Verification**: Live production UAT Stages A (`PASS`), B (`PASS 10/10`), and C (`PASS 12/12`) verified the full `pending` → `confirmed` → `unsubscribed` lifecycle for one controlled UAT identity (preserved in `unsubscribed` state) with existing table counts unchanged (`6` contact enquiries, `38` users, `27` products, `9` orders).

