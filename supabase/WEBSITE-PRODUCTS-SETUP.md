# JUWAIRIA live product catalog setup

The storefront now reads visible products from the shared Supabase catalog. It does not contain a second product list.

## One-time database setup

Run the existing storefront base schema and checkout migration first, then run the Accessories Manager compatibility migration. Finally run `supabase/website-products.sql` in the Supabase SQL Editor.

The website-products migration adds the website display fields and creates the read-only `public.storefront_products` view. Existing products stay hidden from the storefront until you explicitly enable **Show on website** in Admin. Do not run it before the existing `public.products` table and `abm.products` compatibility view exist.

## Public browser key

1. Open the JUWAIRIA Supabase project.
2. Go to Project Settings → API.
3. Copy the **publishable/anon public key** (never the service_role or secret key).
4. In `index.html`, replace `YOUR_SUPABASE_ANON_KEY` in `JUWAIRIA_SUPABASE_ANON_KEY` with that public key.

The project URL is already configured in `index.html`. A publishable/anon key is intended for browser use; the website reads only the filtered `storefront_products` view.

## Secure image uploads from Admin

Add these two values to the local Admin `.env` file only (never commit or send them in chat):
```env
SUPABASE_URL=https://lweinvdolksphcftotkk.supabase.co
SUPABASE_SERVICE_ROLE_KEY=YOUR_SECRET_SERVICE_ROLE_KEY
```
The service-role key is used only by the local Flask server to upload files. It must never be placed in `index.html`, JavaScript, or GitHub. Restart the Admin after changing `.env`. The migration creates a public-read image bucket; browser visitors can read product images, but only the server can upload them.

## Admin usage

In Admin → Products → Add Product/Edit:
- Keep Inventory Category for the manager's stock and reports.
- Choose Website Category to place the item in the storefront's category filters.
- Upload a JPG, PNG, or WEBP image (maximum 5 MB), or add an existing public image URL.
- Add a Website Description.
- Toggle New Arrival, Featured, and Show on website.
- Save. The storefront reads the published catalog from Supabase on page load.

The Admin uploads images server-side to Supabase Storage. Never expose the service-role key in browser code.
