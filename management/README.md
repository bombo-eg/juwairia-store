# JUWAIRIA Management Portal

A standalone management interface inside the repository at `/management/`. It shares the existing Supabase project with the storefront but does not change the storefront's visual design.

## Open locally
Serve the repository root over HTTP (not file://), then open `/management/`.

## Required setup
1. In the Supabase SQL Editor, review and run `supabase/management-schema.sql`.
2. Confirm the existing administrator account has a matching `public.profiles` row with `role = 'admin'`.
3. Keep `js/supabase-config.js` limited to the project URL and publishable anon key. Never put a service_role key in browser code.
4. Test with a non-production account before entering real transactions.

## Current implementation stage
- Separate management shell and Supabase admin authentication.
- Business and website management navigation.
- Dashboard counts, Products and Suppliers screens, Expenses and Capital records, CSV export and business dropdown settings.
- Storefront order list and order status updates; COD courier and settlement fields update the original order.
- Collection creation and product assignment; media upload to the existing public product-images bucket.
- Purchase posting RPC with weighted-average costing, stock movement, supplier payment and cash ledger entries.
- Content-only CMS record editor foundation. Existing storefront sections still need their exact content keys mapped before edits can publish to the live storefront.
- Returns, complete cash/COGS reports, manual order creation, product multi-image galleries and end-to-end storefront publishing are not yet complete. Do not use this as a live accounting system until those workflows and calculations are implemented and tested.

## Accounting safeguards
Inventory purchases are inventory assets, not operating expenses. Pending COD is a receivable, not available cash. The existing storefront checkout currently decrements stock in `place_order()`; do not add a second stock deduction trigger until the checkout function is updated to post the same stock ledger transaction atomically.
