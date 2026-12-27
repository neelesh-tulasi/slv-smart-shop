# Database Migration Notes

- **Engine Compatibility:** SQLAlchemy 2.x models use portable column types (`Numeric(12,2)`, `Numeric(12,3)`, `Boolean`, `DateTime`, `Text`) compatible with both **SQLite** (local dev) and **PostgreSQL** (`psycopg` v3 on Render).
- **Non-Destructive Column Additions:** `_ensure_selection_columns()` in `app.py` runs automatically on startup via `inspect(db.engine)` and safely `ALTER TABLE ... ADD COLUMN` if any of the following columns are missing:
  - `customer_selections`: `verified_by`, `verified_at`, `rejection_reason`
  - `selection_items`: `approved_qty`, `is_available`, `verification_note`
- **Production PostgreSQL Driver:** `config.py` normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://` using `psycopg[binary]>=3.2.0`.
- **SQLite Development:** When `DATABASE_URL` is unset, `config.py` uses `sqlite:///database/shop.db` unchanged.
