# Complete Testing Report

## Automated Test Suite (`pytest`)
Command: `.\.venv\Scripts\python -m pytest -v`  
Result: **12 / 12 passed** (in-memory isolated SQLite DB; production/local `shop.db` untouched).

| Test Case | Scenarios Covered | Result |
|---|---|---|
| `test_unknown_stock_distinct_from_zero` | `NULL` vs `0` opening stock | Passed |
| `test_agarbathi_50_offer_12_plus_1_and_isolation` | ₹50 12+1 offer, 13 stock deduction, isolation from ₹10, cancel reversal | Passed |
| `test_wholesale_dozen_rate_manual_not_multiplied` | Manual ₹100 dozen rate (not ₹120) | Passed |
| `test_customer_selection_no_prices_no_stock_deduction` | Customer browse/submit, no prices, no stock deduction | Passed |
| `test_flexible_pricing_and_historical_accuracy` | Per-customer reference prices, immutable bill snapshots | Passed |
| `test_split_payment_credit_approval_pdf_and_whatsapp` | Split Cash+UPI+Credit, manual credit approval, 25-day limit, PDF & WhatsApp | Passed |
| `test_unpaid_bill_marked_as_paid` | Unpaid → Partial → Paid via Cash/UPI | Passed |
| `test_product_image_upload_optimize_replace_delete_and_security` | Resize/WebP optimize, reject fake/txt files, upload, customer/admin display, placeholder, delete | Passed |
| `test_hybrid_pwa_owner_vs_customer_website_separation` | Owner PWA manifest/icons/SW vs normal customer site, live polling API | Passed |
| `test_verified_selection_to_billing_workflow_and_duplicate_guard` | Unverified billing blocked, qty modify, unavailable item, Verify → Bill, duplicate bill blocked, public status page | Passed |
| `test_purchase_draft_confirm_negative_stock_and_damage` | Negative stock guard, damaged adjustment, Draft vs Confirmed purchase | Passed |
| `test_reports_csv_pdf_offline_pwa_and_csrf` | Dashboard, CSV/PDF exports, `/admin/offline`, logout auth guard, CSRF 400 check | Passed |

## Not Tested Automated Here
- Physical Android Chrome WebAPK home-screen install (requires live HTTPS Render URL on an Android device).
- Live Render PostgreSQL connection (verified locally via URL normalization checks; live DB runs on Render).
