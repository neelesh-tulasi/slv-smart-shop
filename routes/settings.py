import os
from datetime import datetime
from flask import Blueprint, Response, current_app, flash, redirect, render_template, request, send_file, url_for
from extensions import db
from models.admin import AuditLog, Setting
from routes.auth import login_required
from services.qr_service import generate_qr_png

settings_bp = Blueprint("settings", __name__, url_prefix="/admin/settings")


@settings_bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        Setting.set("shop_name", (request.form.get("shop_name") or "").strip())
        Setting.set("shop_address", (request.form.get("shop_address") or "").strip())
        Setting.set("shop_phone", (request.form.get("shop_phone") or "").strip())
        Setting.set("bill_prefix", (request.form.get("bill_prefix") or "SLV").strip().upper())
        Setting.set("max_credit_days", str(min(25, max(1, request.form.get("max_credit_days", type=int) or 25))))
        Setting.set("qr_base_url", (request.form.get("qr_base_url") or "").strip())
        db.session.commit()
        flash("Settings saved.", "success")
        return redirect(url_for("settings.index"))

    qr_base = Setting.get("qr_base_url") or request.host_url.rstrip("/")
    selection_url = f"{qr_base.rstrip('/')}/select/?source=qr"
    tablet_url = f"{qr_base.rstrip('/')}/select/?source=tablet"
    audit_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(30).all()

    return render_template(
        "admin/settings/index.html",
        shop_name=Setting.get("shop_name", current_app.config["SHOP_NAME"]),
        shop_address=Setting.get("shop_address", ""),
        shop_phone=Setting.get("shop_phone", ""),
        bill_prefix=Setting.get("bill_prefix", "SLV"),
        max_credit_days=Setting.get("max_credit_days", "25"),
        qr_base_url=Setting.get("qr_base_url", ""),
        selection_url=selection_url,
        tablet_url=tablet_url,
        audit_logs=audit_logs,
    )


@settings_bp.route("/qr-code.png")
@login_required
def qr_code_image():
    qr_base = Setting.get("qr_base_url") or request.host_url.rstrip("/")
    selection_url = f"{qr_base.rstrip('/')}/select/?source=qr"
    png_bytes = generate_qr_png(selection_url)
    return Response(png_bytes, mimetype="image/png")


@settings_bp.route("/backup-db")
@login_required
def backup_db():
    uri = current_app.config["SQLALCHEMY_DATABASE_URI"]
    if not uri.startswith("sqlite:///"):
        flash("Direct file backup is for SQLite databases only. Use pg_dump for PostgreSQL.", "info")
        return redirect(url_for("settings.index"))
    db_path = uri.replace("sqlite:///", "", 1)
    if not os.path.exists(db_path):
        flash("Database file not found.", "danger")
        return redirect(url_for("settings.index"))
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        db_path,
        as_attachment=True,
        download_name=f"slv_shop_backup_{stamp}.db",
    )
