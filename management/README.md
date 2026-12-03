# JUWAIRIA Accessories Manager

A separate management workspace at `/management/`. It uses the existing Supabase project and does not change the storefront UI or storefront files.

## Open locally
1. Pull the latest `backend-admin-foundation` branch.
2. From the repository root run `python -m http.server 8000`.
3. Open `http://localhost:8000/management/`.

## Required setup
- Run `supabase/management-schema.sql` in the Supabase SQL Editor.
- Sign in with a Supabase Auth user whose `public.profiles.role` is `admin`.
- `js/supabase-config.js` contains only the public project URL and publishable anon key. Never put a service_role key in browser code.
- The portal enforces the existing Supabase Row Level Security. It intentionally does not bypass administrator authentication.

## Included in this build
- Responsive management shell, navigation, sign-in, admin-role verification and live Supabase connection.
- Dashboard KPIs, inventory alerts, pending COD alert and cash snapshot.
- Products: catalog, add/edit, stock thresholds and opening stock ledger entry.
- Suppliers: directory and purchase / payment totals.
- Purchases: purchase posting through `post_business_purchase`, including weighted-average cost and stock movement.
- Orders: order list, secure manual order creation through `place_order`, order detail review, fulfillment status and COD settlement updates.
- Expenses: add/list/delete and cash-ledger entry.
- Returns: return posting through `post_business_return`, linked to an original order item, with optional restocking and refund status.
- Stock adjustments: transactional posting through `post_stock_adjustment`.
- COD tracking, owner capital transactions, monthly reports, CSV exports and editable dropdown settings.

## Known workflow limits in this first build
- A purchase form currently posts one product line per purchase. Multi-line purchase editing and safe purchase reversal/deletion still need to be added.
- Order creation currently adds one product line. Adding/removing multiple lines inside an existing order and a full edit form for every order cost field remain follow-up work.
- Returns are linked to an original order item so the system can validate returned quantity; standalone unlinked product returns are not enabled.
- Dashboard/report profit calculations use the stored order item cost snapshots and current expense records. Reconcile against source records before using as formal accounts.
- The storefront still owns its current public layout and checkout flow; this portal does not alter its design.

## Accounting safeguards
- Inventory purchases are inventory assets, not operating expenses.
- Pending COD is a receivable, not available cash.
- Purchase posting, returns and stock adjustments use transactional database functions.
- The storefront checkout already reduces stock in `place_order()`; do not add a second stock deduction trigger.
- Cash-ledger entries are recorded for purchase payments, expenses, owner capital and order collections.
