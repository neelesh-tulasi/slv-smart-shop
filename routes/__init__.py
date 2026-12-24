def register_blueprints(app):
    from routes.auth import auth_bp
    from routes.dashboard import dashboard_bp
    from routes.categories import categories_bp
    from routes.products import products_bp
    from routes.customer_select import customer_select_bp
    from routes.selections import selections_bp
    from routes.billing import billing_bp
    from routes.inventory import inventory_bp
    from routes.suppliers import suppliers_bp
    from routes.purchases import purchases_bp
    from routes.customers import customers_bp
    from routes.payments import payments_bp
    from routes.reports import reports_bp
    from routes.settings import settings_bp

    for bp in (
        auth_bp,
        dashboard_bp,
        categories_bp,
        products_bp,
        customer_select_bp,
        selections_bp,
        billing_bp,
        inventory_bp,
        suppliers_bp,
        purchases_bp,
        customers_bp,
        payments_bp,
        reports_bp,
        settings_bp,
    ):
        app.register_blueprint(bp)
