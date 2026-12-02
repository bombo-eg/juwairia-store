# JUWAIRIA — Storefront backend setup

The storefront and admin dashboard use Supabase directly from the static HTML site. No Next.js middleware or server-side npm setup is required.

## One-time database migration

The base schema was created earlier. Run the **new migration** once in Supabase SQL Editor:

`supabase/migrations/20261125_storefront_checkout.sql`

This adds catalog merchandising fields and the secure `place_order` RPC. It also removes public direct order inserts so checkout can only create an order through the trusted transaction. The RPC recalculates prices from the database, validates stock, decrements inventory, and writes the order plus items atomically.

SQL Editor:
https://supabase.com/dashboard/project/lweinvdolksphcftotkk/sql/new

## Storefront

- `index.html` loads active products and inventory from `public.products`.
- Checkout supports Cash on Delivery and manual InstaPay instructions; it does not process card payments.
- Order totals are calculated server-side. Stock is reserved/decremented in the same database transaction.
- Product cards and Quick View use the uploaded product image when available.

## Admin

Open `admin.html` and sign in with the Supabase Auth account whose `profiles.role` is `admin`.
- Add/edit/hide/delete products.
- Set actual stock, price, categories, featured/new/best-seller/lookbook flags.
- Upload product images to the `product-images` Storage bucket.
- Review customer/address/order items and update order status.

## Before launch

1. Run both SQL files above in order.
2. Sign in to Admin and add the real catalog, prices, and actual stock. Do not use placeholder stock.
3. Upload real product images.
4. Place a test order with a test product, verify the order appears in Admin and stock decreases.
5. Confirm RLS and Storage policies in Supabase before publishing the branch to production.

Never put a Supabase service-role key in browser code. The browser config must contain only the public publishable/anon key.
