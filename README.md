# Sri Lakshmi Venkateshwara – Smart Shop Management & Customer Product Selection System

Full-stack Flask + SQLAlchemy + Bootstrap 5 web application for **SRI LAKSHMI VENKATESHWARA TAILORING MATERIALS AND AGARBATHIS**.

## Quick Start (Windows)
The application is already configured in this folder with a `.venv` virtual environment and seeded SQLite database (`database/shop.db`).

```powershell
.\.venv\Scripts\python app.py
```

- **Customer Product Selection (QR / Tablet, NO prices):** `http://127.0.0.1:5000/select/`
- **Owner / Admin Login:** `http://127.0.0.1:5000/admin/login`
  - Default username: `owner`
  - Default password: `slv12345` *(Change this immediately after first login under **Change Password**)*

## Automated Tests
```powershell
.\.venv\Scripts\python -m pytest -v
```

## Key Features Implemented
- Owner/Admin interface (Dashboard, Categories, Dynamic Agarbathi Fragrances/Wholesale Dozen Rates/₹50 12+1 Offer, Products & Variants, Stock Setup with Unknown vs Zero tracking, Suppliers, Purchases, Customers, Split Cash/UPI Payments, Manual 25-day Credit Approval, PDF Receipts, WhatsApp Share Link, Reports, QR Code Generator, DB Backup, PWA support).
- Separate Customer Selection interface (NO login, NO prices, NO stock deduction, unique `SEL-` reference number).
- Deployment-ready `Procfile` and `render.yaml` for publishing online (Render/Railway/PostgreSQL).
