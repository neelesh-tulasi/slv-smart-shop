# Deployment Guide (Render + PostgreSQL)

1. **PostgreSQL Database on Render:**
   - In Render Dashboard → **New + → PostgreSQL** (`Free` plan).
   - Copy the **Internal Database URL**.
2. **Web Service on Render:**
   - **New + → Web Service** → connect `neelesh-tulasi/slv-smart-shop` (`main` branch).
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app --bind 0.0.0.0:$PORT`
3. **Environment Variables:**
   - `DATABASE_URL` = *(Internal Database URL from step 1)*
   - `SECRET_KEY` = *(Generate a strong random key)*
   - `SESSION_COOKIE_SECURE` = `1`
4. **Post-Deploy Setup:**
   - Open `https://<your-service>.onrender.com/admin/login` (`owner` / `slv12345`) and change your password.
   - Go to **Settings & QR**, set **Public Website URL** to `https://<your-service>.onrender.com`, save, and download the printed Shop QR code.
