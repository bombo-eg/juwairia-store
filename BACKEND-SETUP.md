# JUWAIRIA backend activation

The admin dashboard and database schema are prepared on the backend-admin-foundation branch.

1. Create a Supabase project at https://supabase.com/dashboard.
2. In Project Settings → API, copy the Project URL and anon/publishable key into js/supabase-config.js.
3. Open Supabase SQL Editor and run supabase/schema.sql.
4. Create your admin account in Authentication → Users. Copy its User UID, then run:

    insert into public.profiles(id, role)
    values ('YOUR_AUTH_USER_UUID', 'admin')
    on conflict(id) do update set role = 'admin';

5. Open /admin.html and sign in.

Security notes:
- Only the Project URL and anon/publishable key belong in js/supabase-config.js.
- Never expose the service_role key or a secret key in browser code or GitHub.
- RLS protects products, orders, profiles, and product image storage.
- Product image storage bucket: product-images.

Important: the existing storefront checkout is still demo-only. Do not treat customer orders as live until the storefront integration and an end-to-end test are completed. Payments remain manual COD / InstaPay; no card details are collected.
