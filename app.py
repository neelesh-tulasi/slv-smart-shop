import os
import secrets
from flask import Flask, abort, render_template, request, send_from_directory, session
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from extensions import db
from routes import register_blueprints


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    register_blueprints(app)

    @app.route("/admin/sw.js")
    def admin_service_worker():
        resp = send_from_directory(os.path.join(app.root_path, "static"), "sw.js", mimetype="application/javascript")
        resp.headers["Service-Worker-Allowed"] = "/admin/"
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return resp

    @app.route("/admin/offline")
    def admin_offline():
        return render_template("admin/offline.html")

    def get_csrf_token() -> str:
        token = session.get("_csrf_token")
        if not token:
            token = secrets.token_hex(32)
            session["_csrf_token"] = token
        return token

    app.jinja_env.globals["csrf_token"] = get_csrf_token

    @app.before_request
    def csrf_protect():
        if not app.config.get("WTF_CSRF_ENABLED", True):
            return
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            expected = session.get("_csrf_token")
            submitted = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
            if not expected or not submitted or not secrets.compare_digest(expected, submitted):
                abort(400, description="CSRF validation failed. Please refresh the page and try again.")

    @app.context_processor
    def inject_globals():
        from models.admin import Setting
        from models.selection import CustomerSelection
        try:
            shop_name = Setting.get("shop_name", app.config["SHOP_NAME"])
            new_sel_count = CustomerSelection.query.filter_by(status="new").count()
        except Exception:
            shop_name = app.config["SHOP_NAME"]
            new_sel_count = 0
        return {
            "shop_name": shop_name,
            "shop_short_name": app.config["SHOP_SHORT_NAME"],
            "new_sel_badge": new_sel_count,
        }

    @app.template_filter("qty")
    def fmt_qty(val):
        if val is None:
            return "-"
        f = float(val)
        return str(int(f)) if f.is_integer() else f"{f:.3g}"

    @app.template_filter("money")
    def fmt_money(val):
        if val is None:
            return "0.00"
        return f"{float(val):,.2f}"

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(e):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    with app.app_context():
        import models  # noqa: F401
        db.create_all()
        _ensure_selection_columns()
        if not app.config.get("TESTING") and not models.Admin.query.first():
            from seed import seed_defaults
            seed_defaults(include_sample_data=True)

    return app


def _ensure_selection_columns():
    """Safely add new verification columns to existing SQLite/PostgreSQL tables without data loss."""
    from sqlalchemy import inspect, text
    inspector = inspect(db.engine)
    existing_tables = inspector.get_table_names()
    if "customer_selections" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("customer_selections")}
        stmts = []
        if "verified_by" not in cols:
            stmts.append("ALTER TABLE customer_selections ADD COLUMN verified_by INTEGER")
        if "verified_at" not in cols:
            stmts.append("ALTER TABLE customer_selections ADD COLUMN verified_at TIMESTAMP")
        if "rejection_reason" not in cols:
            stmts.append("ALTER TABLE customer_selections ADD COLUMN rejection_reason TEXT")
        for s in stmts:
            db.session.execute(text(s))
    if "selection_items" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("selection_items")}
        stmts = []
        if "approved_qty" not in cols:
            stmts.append("ALTER TABLE selection_items ADD COLUMN approved_qty NUMERIC(12, 3)")
        if "is_available" not in cols:
            stmts.append("ALTER TABLE selection_items ADD COLUMN is_available BOOLEAN NOT NULL DEFAULT TRUE")
        if "verification_note" not in cols:
            stmts.append("ALTER TABLE selection_items ADD COLUMN verification_note VARCHAR(255)")
        for s in stmts:
            db.session.execute(text(s))
    db.session.commit()


app = create_app()


if __name__ == "__main__":
    # Auto-seed initial master categories & default owner if DB is empty
    with app.app_context():
        from seed import seed_defaults
        seed_defaults(include_sample_data=True)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
