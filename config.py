import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
PRODUCT_UPLOAD_DIR = UPLOAD_DIR / "products"
PURCHASE_UPLOAD_DIR = UPLOAD_DIR / "purchase_bills"

# Ensure runtime directories exist
for folder in (DATABASE_DIR, PRODUCT_UPLOAD_DIR, PURCHASE_UPLOAD_DIR):
    folder.mkdir(parents=True, exist_ok=True)


def _normalize_database_url(url: str | None) -> str:
    if not url:
        return f"sqlite:///{(DATABASE_DIR / 'shop.db').as_posix()}"
    # Render/Heroku compatibility: normalize to psycopg v3 driver
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "slv-dev-secret-change-in-production-2026")
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.environ.get("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB max upload
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    ALLOWED_DOC_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "pdf"}
    PRODUCT_UPLOAD_DIR = str(PRODUCT_UPLOAD_DIR)
    PURCHASE_UPLOAD_DIR = str(PURCHASE_UPLOAD_DIR)
    SHOP_NAME = "SRI LAKSHMI VENKATESHWARA TAILORING MATERIALS AND AGARBATHIS"
    SHOP_SHORT_NAME = "Sri Lakshmi Venkateshwara"
    MAX_CREDIT_DAYS = 25
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "test-secret-key"
    WTF_CSRF_ENABLED = False
