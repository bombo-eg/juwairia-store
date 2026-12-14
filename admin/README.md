# Accessories Business Manager — Supabase-connected build

This is a Supabase-connected copy of the original Flask application. The original `templates/` pages and `static/style.css` are retained; the database adapter now uses the JUWAIRIA Supabase PostgreSQL database. The storefront and manager share the same `public.products`, `public.orders`, and `public.order_items` records.

## Important

- Do not upload `.env` to GitHub or share its contents in chat.
- This app uses a PostgreSQL database connection URI on the Flask server. It does **not** put a Supabase service-role key in browser code.
- The Flask app now has a password gate because it can edit business records and runs on your local network.
- The manager schema migration must be run once before the app starts.

## 1. Apply the Supabase migration

1. Open the existing JUWAIRIA Supabase project.
2. Open SQL Editor.
3. Run the existing storefront schema and checkout migration first if they are not already installed.
4. Open `../supabase/accessories-app-compat.sql`, copy the full SQL, and run it.
5. Confirm the query finishes successfully before starting the Flask app.

This migration creates the `abm` compatibility schema for suppliers, purchases, expenses, returns, stock adjustments, capital and settings. It also exposes compatibility views for products, orders and order items, so the existing Flask templates and route structure can continue using their familiar column names. Product stock is shared with storefront checkout.

## 2. Configure the local connection

1. In this folder, copy `.env.example` and name the copy `.env`.
2. In Supabase: **Project Settings → Database → Connection string → URI**.
3. Copy the PostgreSQL URI into `SUPABASE_DB_URL` in `.env`. Use the Session Pooler URI if the direct connection is not reachable from your network.
4. Replace `[YOUR-PASSWORD]` locally with your database password.
5. Set a strong `APP_PASSWORD` and a long random `APP_SECRET_KEY`.
6. Save `.env`. Never commit it.

Do not paste the database password into ChatGPT. It belongs only in the local `.env` file.

## 3. Start the app

- Windows: double-click `Start_App.bat`.
- macOS: double-click `Start_App.command`.
- Open `http://127.0.0.1:5000` and sign in with your `APP_PASSWORD`.

The app can still be reached by another device on the same Wi-Fi using the LAN address printed in the terminal. Share the manager password only with the person you trust.

## 4. Shared data behavior

- Products created or edited in this manager are written to `public.products`, so the storefront catalog reads the same records.
- Purchases, returns and stock adjustments update `public.products.stock`.
- Storefront checkouts remain in `public.orders` and `public.order_items`, and appear in the manager.
- Cancelling an order releases its reserved stock; reactivating it reserves stock again.
- The manager's supplier, purchase, expense, return, adjustment, capital and dropdown records are stored in the `abm` schema.
- The original local SQLite database is no longer used by this build.

## 5. Backups

The Dashboard's Backup Now action creates a local JSON snapshot in `backups/`. This is an export snapshot, not a substitute for Supabase's own database backups.

## 6. Rollback

The migration creates a separate `abm` schema and adds fields to existing storefront tables. It does not drop storefront tables. If you decide not to use this manager, stop the Flask app; do not drop the `abm` schema without checking whether it contains business data.
