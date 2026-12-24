from functools import wraps
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from extensions import db
from models.admin import Admin, utcnow
from services.audit_service import log_action

auth_bp = Blueprint("auth", __name__)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_id"):
            flash("Please log in to access the owner dashboard.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return f(*args, **kwargs)

    return decorated


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def login():
    if session.get("admin_id"):
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        admin = Admin.query.filter_by(username=username, is_active=True).first()
        if admin and admin.check_password(password):
            session.clear()
            session["admin_id"] = admin.id
            session["admin_name"] = admin.full_name
            session["admin_role"] = admin.role
            admin.last_login_at = utcnow()
            log_action("admin_login", "admin", admin.id, {"username": username}, admin_id=admin.id)
            db.session.commit()
            next_url = request.args.get("next")
            if next_url and next_url.startswith("/admin"):
                return redirect(next_url)
            return redirect(url_for("dashboard.index"))
        flash("Invalid username or password.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/admin/logout", methods=["POST"])
@login_required
def logout():
    admin_id = session.get("admin_id")
    log_action("admin_logout", "admin", admin_id, admin_id=admin_id)
    db.session.commit()
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/admin/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    admin = db.session.get(Admin, session["admin_id"])
    if request.method == "POST":
        current_pw = request.form.get("current_password") or ""
        new_pw = request.form.get("new_password") or ""
        confirm_pw = request.form.get("confirm_password") or ""
        if not admin.check_password(current_pw):
            flash("Current password is incorrect.", "danger")
        elif len(new_pw) < 6:
            flash("New password must be at least 6 characters.", "danger")
        elif new_pw != confirm_pw:
            flash("New passwords do not match.", "danger")
        else:
            admin.set_password(new_pw)
            log_action("password_changed", "admin", admin.id, admin_id=admin.id)
            db.session.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("dashboard.index"))
    return render_template("auth/change_password.html")
