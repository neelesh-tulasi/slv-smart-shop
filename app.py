import os
from flask import Flask, render_template, send_from_directory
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
        if not app.config.get("TESTING") and not models.Admin.query.first():
            from seed import seed_defaults
            seed_defaults(include_sample_data=True)

    return app


app = create_app()


if __name__ == "__main__":
    # Auto-seed initial master categories & default owner if DB is empty
    with app.app_context():
        from seed import seed_defaults
        seed_defaults(include_sample_data=True)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
