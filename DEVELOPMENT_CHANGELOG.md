# Development Changelog

## Recent Master Upgrade
- **Owner Dashboard (`routes/dashboard.py`, `templates/admin/dashboard.html`):** Added Weekly sales, Monthly sales, Total customers, Recent purchases, and a 7-day sales Chart.js visualization.
- **Verified Selection → Billing (`models/selection.py`, `routes/selections.py`, `routes/billing.py`, `services/billing_service.py`):**
  - Replaced legacy direct conversion with explicit Owner Verification (`New`, `Under Review`, `Verified – Ready for Billing`, `Bill Created`, `Rejected`, `Cancelled`).
  - Added item-level `approved_qty`, `is_available`, and `verification_note`.
  - Gated `Create Bill` strictly behind `Verified – Ready for Billing` and blocked duplicate bills per selection.
  - Added public no-price selection status view (`/select/status/<ref>`).
- **Stock & Purchases (`services/stock_service.py`, `routes/purchases.py`):**
  - Prevented negative stock on counted products unless `allow_negative=True`.
  - Added Draft vs Confirmed purchase workflow (only Confirmed increases stock).
- **Customer History (`routes/customers.py`, `templates/admin/customers/detail.html`):** Added Total Purchases, Total Paid, Last Purchase Date, Payment History, and Previous Selections. Added `Other` to Customer Business Types (`seed.py`).
- **Reports & Exports (`routes/reports.py`, `templates/admin/reports/index.html`):** Added CSV export, PDF export, Confirmed Purchases report, and Stock Adjustments report.
- **Owner PWA & Security (`app.py`, `static/sw.js`, `templates/admin/offline.html`, `base_admin.html`, `base_customer.html`, `auth/login.html`):**
  - Added `/admin/offline` fallback page and navigation offline fallback in `sw.js` while keeping all admin/billing responses `no-store`.
  - Added session-based CSRF validation on all state-changing POST requests.
  - Fixed Render PostgreSQL driver (`psycopg[binary]>=3.2.0` + `postgresql+psycopg://` in `config.py`).
